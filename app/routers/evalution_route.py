import os
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request
from langsmith import Client, traceable
from typing_extensions import Annotated, TypedDict

from app.dependencies.rag_retriever import RAGRetriver

load_dotenv()

langsmith_api_key = os.getenv("LANGSMITH_API_KEY")
if langsmith_api_key:
    os.environ["LANGSMITH_API_KEY"] = langsmith_api_key

router = APIRouter(tags=["Evalution"])

client = Client()


class CorrectnessGrade(TypedDict):
    """Structured grading output for factual correctness."""

    # Explain reasoning before the final boolean score so the model reasons step by step.
    explanation: Annotated[str, ..., "Explain your reasoning for the score"]
    correct: Annotated[bool, ..., "True if the answer is correct, False otherwise."]


correctness_instructions = """You are a teacher grading a quiz.

You will be given a QUESTION, the GROUND TRUTH (correct) ANSWER, and the STUDENT ANSWER.

Here is the grade criteria to follow:
(1) Grade the student answers based ONLY on their factual accuracy relative to the ground truth answer.
(2) Ensure that the student answer does not contain any conflicting statements.
(3) It is OK if the student answer contains more information than the ground truth answer, as long as it is factually accurate relative to the ground truth answer.

Correctness:
A correctness value of True means that the student's answer meets all of the criteria.
A correctness value of False means that the student's answer does not meet all of the criteria.

Explain your reasoning in a step-by-step manner to ensure your reasoning and conclusion are correct.

Avoid simply stating the correct answer at the outset."""


class RelevanceGrade(TypedDict):
    """Structured grading output for answer relevance."""

    explanation: Annotated[str, ..., "Explain your reasoning for the score"]
    relevant: Annotated[bool, ..., "Provide the score on whether the answer addresses the question"]


relevance_instructions = """You are a teacher grading a quiz.

You will be given a QUESTION and a STUDENT ANSWER.

Here is the grade criteria to follow:
(1) Ensure the STUDENT ANSWER is concise and relevant to the QUESTION
(2) Ensure the STUDENT ANSWER helps to answer the QUESTION

Relevance:
A relevance value of True means that the student's answer meets all of the criteria.
A relevance value of False means that the student's answer does not meet all of the criteria.

Explain your reasoning in a step-by-step manner to ensure your reasoning and conclusion are correct.

Avoid simply stating the correct answer at the outset."""


@traceable()
def rag_bot(question: str, llm, rag_retriver: RAGRetriver) -> dict:
    """Retrieve relevant document chunks and generate a grounded answer."""
    docs = rag_retriver.retrive(question, initial_top_k=20, final_top_k=4)
    docs_string = "\n\n".join(
        doc["content"] if isinstance(doc, dict) else doc.page_content
        for doc in docs
    )

    instructions = (
        "You are a helpful assistant who is good at analyzing source information and answering questions. "
        "Use the following source documents to answer the user's questions. "
        "If you don't know the answer, just say that you don't know. "
        "Use three sentences maximum and keep the answer concise.\n\n"
        f"Documents:\n{docs_string}"
    )

    ai_msg = llm.invoke([
        {"role": "system", "content": instructions},
        {"role": "user", "content": question},
    ])
    return {"answer": ai_msg.content, "documents": docs}


def _serialize_experiment_results(experiment_results) -> dict:
    """Convert LangSmith ExperimentResults into a JSON-serializable summary."""
    rows = []
    for row in experiment_results:
        eval_results = row.get("evaluation_results") or {}
        rows.append({
            "inputs": row["example"].inputs if row.get("example") else None,
            "outputs": row["run"].outputs if row.get("run") else None,
            "evaluation_results": [
                {
                    "key": res.key,
                    "score": res.score,
                    "comment": res.comment,
                }
                for res in eval_results.get("results", [])
            ],
        })

    return {
        "experiment_name": experiment_results.experiment_name,
        "experiment_id": str(experiment_results.experiment_id),
        "url": experiment_results.url,
        "total_examples": len(rows),
        "results": rows,
    }


@router.get("/test")
def evaluete(request: Request):
    """Run LangSmith RAG evaluation on the configured dataset."""
    embedding_manager = getattr(request.app.state, "embedding_manager", None)
    vector_store = getattr(request.app.state, "vector_store", None)
    llm = getattr(request.app.state, "llm", None)
    reranker = getattr(request.app.state, "reranker", None)

    if embedding_manager is None or vector_store is None or llm is None:
        raise HTTPException(
            status_code=503,
            detail="Application services (embedding_manager, vector_store, llm) are not initialized.",
        )

    rag_retriver = RAGRetriver(
        embedding_manager=embedding_manager,
        vectorstore=vector_store,
        reranker=reranker,
    )

    relevance_llm = llm.with_structured_output(RelevanceGrade, method="json_schema", strict=True)
    grader_llm = llm.with_structured_output(CorrectnessGrade, method="json_schema", strict=True)

    def target(inputs: dict) -> dict:
        return rag_bot(inputs["question"], llm=llm, rag_retriver=rag_retriver)

    def relevance(inputs: dict, outputs: dict) -> bool:
        """A simple evaluator for RAG answer helpfulness."""
        answer = f"QUESTION: {inputs['question']}\nSTUDENT ANSWER: {outputs['answer']}"
        grade = relevance_llm.invoke([
            {"role": "system", "content": relevance_instructions},
            {"role": "user", "content": answer},
        ])
        return grade["relevant"]

    def correctness(inputs: dict, outputs: dict, reference_outputs: dict) -> bool:
        """An evaluator for RAG answer accuracy."""
        answers = (
            f"QUESTION: {inputs['question']}\n"
            f"GROUND TRUTH ANSWER: {(reference_outputs or {}).get('answer', '')}\n"
            f"STUDENT ANSWER: {outputs['answer']}"
        )
        grade = grader_llm.invoke([
            {"role": "system", "content": correctness_instructions},
            {"role": "user", "content": answers},
        ])
        return grade["correct"]

    try:
        experiment_results = client.evaluate(
            target,
            data="Nexus RAG Evalution",
            evaluators=[correctness, relevance],
            experiment_prefix="rag-doc-relevance",
            metadata={"version": "LCEL context, gpt-4-0125-preview"},
        )
        return _serialize_experiment_results(experiment_results)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Evaluation failed: {str(e)}")
