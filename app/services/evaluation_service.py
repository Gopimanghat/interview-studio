from app.services.groq_service import GroqService


CATEGORIES = ("relevance", "accuracy", "clarity", "depth", "evidence")


def calculate_question_score(category_scores: dict[str, float]) -> float:
    values = [float(category_scores.get(category, 0)) for category in CATEGORIES]
    return (sum(values) / len(values) / 5) * 100


class EvaluationService:
    def __init__(self):
        self.groq = GroqService()

    async def evaluate(self, question: str, category: str, answer: str) -> dict:
        if self.groq.configured:
            system = (
                "You are an interview-practice evaluator. Evaluate only answer content using the five-category "
                "0-5 rubric: relevance, accuracy, clarity, depth, evidence. Do not evaluate appearance, accent, "
                "voice, emotion, or identity. Return exactly JSON with category_scores, strengths, improvements, feedback."
            )
            user = f"Question category: {category}\nQuestion: {question}\nAnswer: {answer}"
            data = await self.groq._json_completion(system, user)
            scores = {
                name: max(0, min(5, float(data["category_scores"][name])))
                for name in CATEGORIES
            }
            return {
                "category_scores": scores,
                "strengths": data.get("strengths", [])[:3],
                "improvements": data.get("improvements", [])[:3],
                "feedback": data.get("feedback", ""),
            }

        words = len(answer.split())
        relevance = 4 if words >= 20 else 3
        clarity = 4 if words >= 25 else 3
        depth = 4 if words >= 60 else (3 if words >= 25 else 2)
        evidence = 4 if any(marker in answer.lower() for marker in ("example", "project", "result", "because", "when")) else 2
        accuracy = 3
        scores = {
            "relevance": relevance,
            "accuracy": accuracy,
            "clarity": clarity,
            "depth": depth,
            "evidence": evidence,
        }
        return {
            "category_scores": scores,
            "strengths": ["The answer directly responds to the interview question."] if words >= 10 else ["The response is focused on the question."],
            "improvements": ["Add a concrete example and explain the result of your actions."],
            "feedback": "Use a concise structure: the situation or context, your action, and the outcome.",
        }
