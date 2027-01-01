"""
Model serving with hybrid router integration.
Routes each problem through a ComplexityRouter:
- "student" -> Qwen2.5-Coder-7B QLoRA checkpoint (fast, local)
- "teacher" -> DPO-aligned checkpoint (higher quality, used for complex tasks)
"""

import gc
import os
import sys

_cwd = sys.path[0]
if _cwd in sys.path:
    sys.path.remove(_cwd)
from unsloth import FastLanguageModel
sys.path.insert(0, _cwd)

import torch
from inference.router import ComplexityRouter

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ROUTER_PATH = os.path.join(_PROJECT_ROOT, "models", "router.pkl")
STUDENT_CHECKPOINT = os.path.join(_PROJECT_ROOT, "models", "yeshita_ablation_rank16")
TEACHER_CHECKPOINT = os.path.join(_PROJECT_ROOT, "models", "qlora-primary-dpo", "checkpoint-7")

MAX_SEQ_LENGTH = 512


class HybridModelServer:
    """
    Serves code-generation requests by routing each problem through a
    ComplexityRouter, then generating with the appropriate model.
    Swaps models on 6GB GPUs so student and teacher never stack in VRAM.
    """

    def __init__(
        self,
        router_path: str = ROUTER_PATH,
        student_path: str = STUDENT_CHECKPOINT,
        teacher_path: str = TEACHER_CHECKPOINT,
        max_seq_length: int = MAX_SEQ_LENGTH,
    ):
        self.student_path = student_path
        self.teacher_path = teacher_path
        self.max_seq_length = max_seq_length

        print(f"Loading router from {router_path}...")
        self.router = ComplexityRouter.load(router_path)

        print(f"Loading student model from {student_path}...")
        self.student_model, self.student_tokenizer = FastLanguageModel.from_pretrained(
            model_name=student_path,
            max_seq_length=max_seq_length,
            load_in_4bit=True,
            device_map={"": 0},
        )
        FastLanguageModel.for_inference(self.student_model)

        self._teacher_model = None
        self._teacher_tokenizer = None

    def _load_teacher(self):
        if self._teacher_model is None:
            if self.student_model is not None:
                del self.student_model
                del self.student_tokenizer
                self.student_model = None
                self.student_tokenizer = None
                gc.collect()
                torch.cuda.empty_cache()

            print(f"Loading teacher model from {self.teacher_path}...")
            self._teacher_model, self._teacher_tokenizer = FastLanguageModel.from_pretrained(
                model_name=self.teacher_path,
                max_seq_length=self.max_seq_length,
                load_in_4bit=True,
                device_map={"": 0},
            )
            FastLanguageModel.for_inference(self._teacher_model)

    def _load_student(self):
        if self.student_model is None:
            if self._teacher_model is not None:
                del self._teacher_model
                del self._teacher_tokenizer
                self._teacher_model = None
                self._teacher_tokenizer = None
                gc.collect()
                torch.cuda.empty_cache()

            print(f"Reloading student model from {self.student_path}...")
            self.student_model, self.student_tokenizer = FastLanguageModel.from_pretrained(
                model_name=self.student_path,
                max_seq_length=self.max_seq_length,
                load_in_4bit=True,
                device_map={"": 0},
            )
            FastLanguageModel.for_inference(self.student_model)

    def _generate(self, model, tokenizer, prompt: str, max_new_tokens: int = 512) -> str:
        inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
        outputs = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            pad_token_id=tokenizer.eos_token_id,
        )
        generated = tokenizer.decode(outputs[0], skip_special_tokens=True)
        return generated[len(prompt):].strip()

    def generate(self, problem: str, max_new_tokens: int = 512, force_route: str = None) -> dict:
        route = force_route if force_route in ("student", "teacher") else self.router.predict(problem)
        prompt = f"Problem:\n{problem}\n\nSolve this in Python."

        if route == "teacher":
            self._load_teacher()
            code = self._generate(self._teacher_model, self._teacher_tokenizer, prompt, max_new_tokens)
        else:
            self._load_student()
            code = self._generate(self.student_model, self.student_tokenizer, prompt, max_new_tokens)

        return {"code": code, "route": route}


if __name__ == "__main__":
    server = HybridModelServer()
    result = server.generate("Write a function that adds two numbers.")
    print(f"Route: {result['route']}")
    print(f"Code:\n{result['code']}")