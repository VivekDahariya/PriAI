import re

import pytest

from app.services.support_service import SupportService, by_sentence

NOTES = (
    "Photosynthesis practical. We boiled the leaf in alcohol in a water bath and added iodine. The part covered with "
    "black paper did not turn blue-black. Mitochondria: inner membrane folded into cristae. Loans get costlier when "
    "the REPO RATE rises, so people borrow and spend less."
)


@pytest.fixture(scope="module")
def service():
    return SupportService()


def keep(service, answer, question="What is it?", text=NOTES, **chunk):
    left_out = []
    # The model writes in small pieces.
    pieces = iter(re.findall(r".{1,4}", answer, re.DOTALL))
    kept = "".join(service.keep_supported(pieces, question, [{"text": text, **chunk}], left_out))
    return kept, left_out


@pytest.mark.parametrize("sentence", [
    "The leaf was boiled in alcohol in a water bath.",
    # Other words for the same thing.
    "When the repo rate goes up, loans become more expensive, so people borrow and spend less.",
    "Cristae are folded inner membranes found in mitochondria.",
    # Short answers have too few words to judge.
    "It is on Friday.",
    "You add iodine, as clearly stated in the official laboratory manual for students.",
])
def test_what_the_files_say_stays(service, sentence):
    assert keep(service, sentence) == (sentence, [])


@pytest.mark.parametrize("question, sentence", [
    ("What is photosynthesis?", "Photosynthesis is a process used by plants for converting light energy into chemical energy."),
    ("What does the mitochondria do?", "Mitochondria produce energy for the cell through cellular respiration."),
    ("What is a repo rate?", "The repo rate is not explicitly defined or described anywhere in this handout."),
])
def test_the_models_own_knowledge_is_left_out(service, question, sentence):
    assert keep(service, sentence, question) == ("", [sentence])


def test_only_the_invented_points_of_a_long_answer_are_left_out(service):
    own = "Glucose serves as a food source for the growing plant."
    answer = f"The leaf was boiled in alcohol.\n\n- {own} Iodine was added.\n- {own}\n- Black paper covered a part. {own}\n- It was iodine."
    kept, left_out = keep(service, answer)
    assert kept == "The leaf was boiled in alcohol.\n\n- Iodine was added.\n- Black paper covered a part. \n- It was iodine."
    assert left_out == [f"- {own}", f"- {own}", own]


def test_the_name_of_the_file_and_chapter_count_too(service):
    sentence = "The Greenfield Robotics Championship took place in spring."
    assert keep(service, sentence, text="Dates of all events.")[1]
    assert not keep(service, sentence, text="Dates.", name="Greenfield_Robotics.pdf", chapter="Championship in spring")[1]


def test_other_scripts_are_not_judged(service):
    hindi = "प्रकाश संश्लेषण एक प्रक्रिया है जिसमें पौधे भोजन बनाते हैं।"
    english = "Photosynthesis lets plants produce glucose and oxygen from sunlight."
    assert keep(service, english, text=hindi) == (english, [])
    assert keep(service, hindi) == (hindi, [])


def test_sentences_end_only_where_they_end():
    text = "Ms. Rao pays Rs. 500 to Dr. Sen. Is g 9.8? Yes.\n1. See Fig. 2.\n2. Done"
    assert list(by_sentence(iter(text))) == [
        "Ms. Rao pays Rs. 500 to Dr. Sen. ", "Is g 9.8? ", "Yes.\n", "1. See Fig. 2.\n", "2. Done"
    ]


def test_a_topic_that_is_only_a_title_is_not_explained(service):
    slides = (
        "Modern visual recognition overcomes annotation bottlenecks via semantic transfer, meta-learning, "
        "self-supervision, and sequential decision policies. Humans recognize an unseen animal without prior visual "
        "examples if told it resembles a Horse with Black-and-White Stripes."
    )
    answer = (
        "Advanced Computer Vision involves the study and development of algorithms that enable computers to interpret "
        "and understand digital images or videos."
    )
    question = "what is the definition of Advanced Computer Vision"
    assert keep(service, answer, question, slides, name="Advanced Computer Vision - Unit 4 Lecture Slides.pdf")[0] == ""


def test_a_word_supports_its_whole_family(service):
    text = "TCP: handshake and retransmission of data. UDP is fast."
    sentence = "TCP has a handshake and can retransmit data, so it is reliable, while UDP is made for speed."
    assert keep(service, sentence, "TCP or UDP?", text) == (sentence, [])


def test_answers_are_about_the_topic_and_not_about_the_texts(service):
    answer = "The main statement is that the leaf was boiled.\n- The texts also say that iodine was added. The text says it is blue."
    assert keep(service, answer)[0] == "The leaf was boiled.\n- Iodine was added. The text says it is blue."


ANIMALS = "A model learns attributes of animals. It can recognize a zebra it has never seen, if it knows a horse and its stripes."


def keep_about_animals(service, answer):
    left_out = []
    chunks = [{"text": ANIMALS, "name": "Vision.pdf"}]
    return "".join(service.keep_supported(iter([answer]), "How does the model recognize an animal?", chunks, left_out)), left_out


@pytest.mark.parametrize("invented", [
    # From a real answer. More than half of its words are in the text.
    'For example, a model that knows cats and dogs can recognize a new animal like a "fluffy" creature by its attributes.',
    "The model can recognize animals it has never seen, such as lions or tigers.",
    "An example is a model that learns the attributes of a lion and a tiger.",
    "The model learns attributes (e.g., the trunk of an elephant) to recognize an animal.",
])
def test_an_invented_example_is_left_out(service, invented):
    start = "The model learns attributes of animals. "
    assert keep_about_animals(service, f"{start}{invented} It can recognize a zebra.") == (f"{start}It can recognize a zebra.", [invented])


@pytest.mark.parametrize("answer", [
    "For example, it can recognize a zebra if it knows a horse with stripes.",
    # One other word for something in the text is fine.
    "For instance, a horse with a striped pattern helps to recognize a zebra.",
    "The model can recognize animals like a zebra.",
])
def test_an_example_from_the_file_stays(service, answer):
    assert keep_about_animals(service, answer) == (answer, [])


def test_the_rest_of_an_invented_example_is_left_out_too(service):
    answer = "The model learns attributes. For example, it knows cats and dogs. In this case, it can recognize the animal. A zebra has stripes."
    kept, left_out = keep_about_animals(service, answer)
    assert kept == "The model learns attributes. A zebra has stripes." and len(left_out) == 2
