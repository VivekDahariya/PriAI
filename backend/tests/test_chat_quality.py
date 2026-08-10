from app.services.chat_service import ChatService


chat = ChatService()


def ask(
    question,
    ai_id="computer_science"
):

    response = chat.ask(

        ai_id=ai_id,

        question=question

    )


    print()
    print("QUESTION")
    print("-" * 50)

    print(question)


    print()
    print("ANSWER")
    print("-" * 50)

    print(response["answer"])


    print()
    print("SOURCES")
    print("-" * 50)

    for source in response["sources"]:

        print(
            source["source"]
        )


    print()
    print("=" * 70)


# ---------------------------------------
# Direct Answer
# ---------------------------------------

ask(
    "What programming languages are mentioned?",
    ai_id="computer_science"
)


# ---------------------------------------
# Missing Knowledge
# ---------------------------------------

ask(
    "What is the capital of France?",
    ai_id="computer_science"
)


# ---------------------------------------
# Multi-Hop HKR Reasoning
# ---------------------------------------

ask(
    "What optimization method is used for training neural networks?",
    ai_id="test_ai"
)