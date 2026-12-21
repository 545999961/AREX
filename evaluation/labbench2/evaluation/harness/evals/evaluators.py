import ast
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path

from pydantic_ai import Agent
from pydantic_ai.settings import ModelSettings
from pydantic_evals.evaluators import EvaluationReason, Evaluator, EvaluatorContext

from labbench2.cloning.rewards import cloning_reward
from labbench2.seqqa2.registry import VALIDATORS

from .models import EvaluationResult
from .prompts import (
    STRUCTURED_EVALUATION_PROMPT,
    STRUCTURED_EVALUATION_PROMPT_DATA_ACCESS_BENCH_RECALL,
    STRUCTURED_EVALUATION_PROMPT_EXACT_MATCH,
)
from .utils import extract_question_from_inputs, resolve_file_path


@contextmanager
def cloning_scoring_files(actual: Path, original: Path | None):
    """Combine generated artifacts with canonical inputs only for scoring.

    Inject/retrieve must not receive canonical files in their model context.
    These files are joined only after the answer, inside the evaluator.
    Original inputs win collisions, as in the existing file-mode adapter.
    """
    if original is None or actual.resolve() == original.resolve():
        yield actual
        return
    with tempfile.TemporaryDirectory(prefix="labbench2_scoring_files_") as tmp:
        merged = Path(tmp)
        for folder in (actual, original):
            for p in folder.iterdir():
                if p.is_file() and not p.is_symlink():
                    shutil.copy2(p, merged / p.name)
        yield merged


def extract_answer(output: str, answer_regex: str | None) -> dict | None:
    """Extract answer params from LLM output using the answer regex."""
    if not answer_regex:
        return None
    pattern = f"<answer>{answer_regex}</answer>"
    match = re.search(pattern, output, re.IGNORECASE)
    return match.groupdict() if match else None


class LLMJudgeEvaluator(Evaluator):
    """Semantic evaluation using LLM. Returns 1.0 (correct), 0.0 (incorrect), 0.0 (unsure)."""

    def __init__(
        self,
        model: str = "anthropic:claude-sonnet-4-5",
        temperature: float = 0.0,
        timeout: int = 120,
        prompt_template: str = STRUCTURED_EVALUATION_PROMPT,
    ):
        self.model = model
        self.temperature = temperature
        self.timeout = timeout
        self.prompt_template = prompt_template
        agent_model: object = self.model
        if isinstance(self.model, str) and self.model.startswith(("openai:", "openai-chat:")):
            judge_base_url = (
                os.environ.get("JUDGE_BASE_URL")
                or os.environ.get("OPENAI_BASE_URL")
                or ""
            ).strip()
            judge_api_key = (
                os.environ.get("JUDGE_API_KEY")
                or os.environ.get("OPENAI_API_KEY")
                or ""
            ).strip()
            if judge_base_url or judge_api_key:
                from pydantic_ai.models.openai import OpenAIChatModel
                from pydantic_ai.providers.openai import OpenAIProvider

                model_name = self.model.split(":", 1)[1]
                provider_kwargs: dict[str, str] = {}
                if judge_base_url:
                    provider_kwargs["base_url"] = judge_base_url
                if judge_api_key:
                    provider_kwargs["api_key"] = judge_api_key
                agent_model = OpenAIChatModel(
                    model_name,
                    provider=OpenAIProvider(**provider_kwargs),
                )
        self.agent = Agent(
            model=agent_model,
            output_type=EvaluationResult,
            model_settings=ModelSettings(temperature=self.temperature, timeout=self.timeout,
                **({"extra_body": {"thinking": {"type": "disabled"}}}
                   if os.environ.get("JUDGE_DISABLE_THINKING") == "1" and self.model.startswith(("openai:", "openai-chat:")) else {})),
        )

    async def evaluate(self, ctx: EvaluatorContext[dict | str, str]) -> EvaluationReason:
        question = extract_question_from_inputs(ctx.inputs)

        if not ctx.output or ctx.output.strip() == "":
            return EvaluationReason(value=0.0, reason="No output provided")

        prompt = self.prompt_template.format(
            question=question,
            correct_answer=ctx.expected_output,
            answer=ctx.output,
        )

        try:
            result = await self.agent.run(prompt)
            evaluation = result.output

            result_lower = evaluation.result.lower().strip()
            if result_lower == "correct":
                score = 1.0
            elif result_lower == "incorrect":
                score = 0.0
            elif result_lower == "unsure":
                score = 0.0
            else:
                print(
                    f"Warning: Unexpected LLM judge result '{evaluation.result}' for case {ctx.name}"
                )
                score = 0.0

            return EvaluationReason(value=score, reason=evaluation.rationale)
        except Exception as e:
            print(f"Warning: Evaluation failed for case {ctx.name}: {e}")
            return EvaluationReason(value=0.0, reason=f"Evaluation failed: {e}")


class RewardFunctionEvaluator(Evaluator):
    """Calls reward functions directly for seqqa2 and cloning questions."""

    async def evaluate(self, ctx: EvaluatorContext[dict | str, str]) -> EvaluationReason:
        metadata = ctx.metadata
        if metadata is None:
            raise RuntimeError("Evaluation requires metadata to be set")
        tag = metadata.get("tag")

        # Resolve files_path: if outputs exist, inputs has a tmp dir with input+output files
        # otherwise fall back to the cached input files dir in metadata
        files_path_str = None
        if isinstance(ctx.inputs, dict) and ctx.inputs.get("files_path"):
            files_path_str = ctx.inputs["files_path"]
        elif metadata.get("files_path"):
            files_path_str = metadata["files_path"]
        files_path = Path(files_path_str) if files_path_str else None

        # Handle cloning tag
        if tag == "cloning":
            if files_path is None:
                raise RuntimeError("Cloning evaluation requires files_path in metadata")
            question_id = metadata.get("id")
            if not question_id:
                raise RuntimeError("Cloning evaluation requires question id in metadata")
            ground_truth_filename = f"{question_id}_assembled.fa"
            ground_truth_path = resolve_file_path(ground_truth_filename, None)
            if ground_truth_path is None:
                raise RuntimeError(f"Ground truth file not found: {ground_truth_filename}")

            # Parse validator_params if present
            validator_params = None
            validator_params_value = metadata.get("validator_params")
            if isinstance(validator_params_value, dict):
                # ``create_case`` already normalizes JSON/Python-literal text
                # into a dict.  Calling literal_eval on that dict raises and
                # leaves an otherwise completed case without a score.
                validator_params = validator_params_value
            elif isinstance(validator_params_value, str) and validator_params_value:
                validator_params = ast.literal_eval(validator_params_value)
            elif validator_params_value is not None:
                raise TypeError(
                    "Cloning validator_params must be a dict, string, or null; "
                    f"got {type(validator_params_value).__name__}"
                )

            original = Path(metadata["files_path"]) if metadata.get("files_path") else None
            with cloning_scoring_files(files_path, original) as scoring_files:
                score, reason = await cloning_reward(
                    answer=ctx.output,
                    base_dir=scoring_files,
                    reference_path=ground_truth_path,
                    validator_params=validator_params,
                )
            return EvaluationReason(value=score, reason=reason)

        # Handle seqqa2 tag
        if tag == "seqqa2":
            question_type = metadata.get("type")
            validator = VALIDATORS.get(question_type)
            if not validator:
                return EvaluationReason(
                    value=0.0, reason=f"No validator found for type: {question_type}"
                )

            # Extract answer from LLM output using regex
            answer_regex = metadata.get("answer_regex")
            extracted = extract_answer(ctx.output, answer_regex)
            if extracted is None:
                return EvaluationReason(
                    value=0.0,
                    reason=f"Failed to extract answer. Expected pattern: <answer>{answer_regex}</answer>",
                )

            # Rename "answer" key to validator's expected param name
            if "answer" in extracted and validator.answer_param != "answer":
                extracted[validator.answer_param] = extracted.pop("answer")

            # Combine static params with extracted answer
            validator_params = metadata.get("validator_params", {})
            kwargs = {**validator_params, **extracted}

            # Resolve file path parameters
            for key, value in kwargs.items():
                if key.endswith("_path") and isinstance(value, str):
                    resolved = resolve_file_path(value, files_path)
                    if resolved is None:
                        return EvaluationReason(
                            value=0.0,
                            reason=f"File not found: {value} (checked question dir and validators dir)",
                        )
                    kwargs[key] = resolved

            score = validator.func(**kwargs)
            reason = (
                f"Validator '{question_type}' passed"
                if score == 1.0
                else f"Validator '{question_type}' failed"
            )
            return EvaluationReason(value=score, reason=reason)

        # Handle unknown tag
        return EvaluationReason(value=0.0, reason=f"Unknown tag: {tag}")


class HybridEvaluator(Evaluator):
    """Routes to reward functions (cloning/seqqa2), recall-based judge (dbqa2), exact match (figqa2/tableqa2/suppqa2), or LLM Judge (everything else)."""

    def __init__(
        self,
        llm_model: str = "anthropic:claude-sonnet-4-5",
        llm_temperature: float = 0.0,
        llm_timeout: int = 300,
    ):
        self.reward_evaluator = RewardFunctionEvaluator()
        self.llm_evaluator = LLMJudgeEvaluator(
            model=llm_model, temperature=llm_temperature, timeout=llm_timeout
        )
        self.dbqa2_evaluator = LLMJudgeEvaluator(
            model=llm_model,
            temperature=llm_temperature,
            timeout=llm_timeout,
            prompt_template=STRUCTURED_EVALUATION_PROMPT_DATA_ACCESS_BENCH_RECALL,
        )
        self.exact_match_evaluator = LLMJudgeEvaluator(
            model=llm_model,
            temperature=llm_temperature,
            timeout=llm_timeout,
            prompt_template=STRUCTURED_EVALUATION_PROMPT_EXACT_MATCH,
        )

    async def evaluate(self, ctx: EvaluatorContext[dict | str, str]) -> EvaluationReason:
        # Save the actual score as soon as it exists, before the group report.
        try:
            result = await self._evaluate(ctx)
        except Exception as exc:
            self._save_live_score(ctx, None, f"Evaluation failed: {type(exc).__name__}: {exc}")
            raise
        self._save_live_score(ctx, result.value, getattr(result, "reason", None))
        return result

    @staticmethod
    def _save_live_score(ctx, value, reason):
        trace_dir = os.environ.get("LABBENCH_TOOL_TRACE_DIR")
        if not trace_dir:
            return
        import json, time, uuid
        metadata = ctx.metadata or {}
        case_id = str(metadata.get("id") or ctx.name)
        payload = {
            "schema_version": "labbench2_case_score_v1",
            "recorded_at_ns": time.time_ns(),
            "combo": os.environ.get("LABBENCH_RUN_COMBO", str(metadata.get("tag", "unknown"))),
            "id": case_id,
            "question": str(extract_question_from_inputs(ctx.inputs) or ""),
            "llm_answer": str(ctx.output or ""),
            "scores": {"HybridEvaluator": {"value": value, "reason": reason}},
            "judge_model": os.environ.get("LABBENCH_JUDGE_MODEL"),
            "source": "actual_evaluator_result",
        }
        try:
            directory = Path(trace_dir).parent / "live_scores"
            directory.mkdir(parents=True, exist_ok=True)
            target = directory / (str(payload["recorded_at_ns"]) + "_" + uuid.uuid4().hex + ".json")
            temporary = target.with_suffix(".tmp")
            temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
            temporary.replace(target)
        except OSError as exc:
            print(f"Warning: unable to persist live score for {case_id}: {exc}", flush=True)

    async def _evaluate(self, ctx: EvaluatorContext[dict | str, str]) -> EvaluationReason:
        if ctx.metadata is None:
            raise RuntimeError("Evaluation requires metadata to be set")
        tag = ctx.metadata.get("tag")

        if tag in ("cloning", "seqqa2"):
            return await self.reward_evaluator.evaluate(ctx)

        if tag == "dbqa2":
            return await self.dbqa2_evaluator.evaluate(ctx)

        if tag and tag.startswith(("figqa2", "tableqa2", "suppqa2")):
            return await self.exact_match_evaluator.evaluate(ctx)

        return await self.llm_evaluator.evaluate(ctx)
