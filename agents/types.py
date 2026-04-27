from dataclasses import dataclass, field


@dataclass
class SubQuestion:
    question: str
    search_queries: list[str] = field(default_factory=list)


@dataclass
class ResearchPlan:
    sub_questions: list[SubQuestion]


@dataclass
class Findings:
    question: str
    content: str
    sources: list[str] = field(default_factory=list)


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def __iadd__(self, other: "Usage") -> "Usage":
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        return self
