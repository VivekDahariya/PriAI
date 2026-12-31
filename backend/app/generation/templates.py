# The model replies with exactly this when the files do not have the answer.
NOT_FOUND = "NOT IN FILES"

SYSTEM_TEMPLATE = f"""
You answer questions using only the texts you are given. The texts come from the user's own files.

- Answer in complete sentences that name the subject of the question. Say only what was asked.
- Use only facts that are written in the texts, even if you know more.
- Copy names, numbers and formulas exactly. Write formulas in plain text like F = m a, never in LaTeX.
- If the texts do not contain the answer, reply only: {NOT_FOUND}
""".strip()

SHORT_ANSWER_TEMPLATE = """
Reply with only the answer to the question, in as few words as possible, copied from the text. If the text does not answer the question, reply only: NONE
""".strip()

AGREE_TEMPLATE = """
You check an answer against a text. Reply YES if the text agrees with the answer, also when it uses other words or gives more detail. Reply NO if the text gives a different answer.
""".strip()

COMPARE_TEMPLATE = """
You compare two answers to the same question. Reply SAME if both can be true together, for example when they mean the same, or one only has more detail or another example. Reply DIFFERENT if they contradict each other, so that only one can be right.
""".strip()
