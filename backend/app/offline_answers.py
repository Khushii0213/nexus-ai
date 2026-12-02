"""Small offline reference and calculator. Open-ended generation belongs to an instruction model."""

import ast
import math
import operator
import re

# Topic aliases, an explanation, and a concrete example for follow-up questions.
TOPICS = [
    (
        ("artificial intelligence", "ai"),
        "Artificial intelligence (AI) is the field of building computer systems that can perform tasks such as recognizing speech, making predictions and choosing actions.",
        "A phone's speech recognizer converts the sounds in a voice message into words.",
    ),
    (
        ("machine learning", "ml"),
        "Machine learning is a way to build software that learns patterns from examples. During training, the model adjusts its parameters to reduce errors. It then uses those patterns to make predictions on new inputs.",
        "A spam filter learns from emails labeled spam or legitimate and uses those examples to classify a new email.",
    ),
    (
        ("robotics", "robots", "robot"),
        "Robotics combines mechanics, electronics and software to build machines that sense their surroundings and act on them. A robot typically uses sensors for input, a controller to decide what to do and actuators to move.",
        "A line-following robot reads the track with light sensors and adjusts the speed of its wheels to stay on the line.",
    ),
    (
        ("neural networks", "neural network"),
        "A neural network is a model made of layers of connected mathematical operations. Training adjusts the weights of those connections so the network's outputs better match the examples it sees.",
        "An image classifier can learn visual patterns from labeled photos and use them to predict whether a new photo contains a cat.",
    ),
    (
        ("deep learning",),
        "Deep learning uses neural networks with multiple layers. Each layer transforms the information from the previous layer, allowing the model to learn increasingly complex patterns.",
        "In a vision model, early layers can respond to edges while later layers combine them into shapes associated with objects.",
    ),
    (
        ("python",),
        "Python is a programming language used for automation, data analysis, machine learning and many other tasks. Its readable syntax makes it a common first language.",
        "In Python, `print(2 + 3)` displays `5`.",
    ),
    (
        ("algorithm", "algorithms"),
        "An algorithm is a sequence of steps for solving a problem. It specifies how to turn an input into an output.",
        "To find the largest number in a list, keep the largest value seen so far and compare each new value with it.",
    ),
    (
        ("photosynthesis",),
        "Photosynthesis is the process plants, algae and some bacteria use to capture energy from light. Plants use this energy to make sugars from carbon dioxide and water, releasing oxygen.",
        "A leaf uses sunlight to make sugars that support the plant's growth.",
    ),
    (
        ("gravity",),
        "Gravity is the attraction associated with mass. Near Earth's surface it pulls objects toward the ground, and on larger scales it keeps planets in orbit.",
        "A ball released from your hand accelerates toward Earth.",
    ),
    (
        ("sensor", "sensors"),
        "A sensor measures a physical property and converts it into a signal a system can use.",
        "A wheel encoder measures wheel rotation so a robot can estimate its speed.",
    ),
    (
        ("actuator", "actuators"),
        "An actuator turns a control signal and a source of energy into physical motion.",
        "A servo motor turns a robot arm joint to a requested angle.",
    ),
    (
        ("language model", "language models", "llm", "llms"),
        "A language model learns patterns in sequences of tokens. An instruction-tuned language model has also been trained on examples of requests and appropriate responses, which helps it answer questions and follow directions.",
        "Given a request to explain a loop in Python, an instruction-tuned model can write an explanation and show an example.",
    ),
    (
        ("what is nexus", "nexus ai"),
        "NEXUS is a personal chatbot workspace. It can answer with a connected chat model, retrieve passages from your documents and train a small experimental model in Model Lab.",
        "Upload a document under Knowledge base, select its arrow button and ask a question about its contents.",
    ),
]

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
}


def calculate(query):
    text = (
        re.sub(
            r"^(?:what(?: is|'s)|calculate|evaluate|how much is)\s+",
            "",
            query.strip().lower(),
        )
        .rstrip("?!. ")
        .strip()
    )
    text = text.replace("×", "*").replace("÷", "/").replace("^", "**")
    for word, sign in (
        ("plus", "+"),
        ("minus", "-"),
        ("times", "*"),
        ("multiplied by", "*"),
        ("divided by", "/"),
    ):
        text = re.sub(r"\b" + word + r"\b", sign, text)
    text = re.sub(r"(\d+(?:\.\d+)?)\s*%\s+of\s+", r"(\1/100)*", text)
    if (
        len(text) > 150
        or not re.fullmatch(r"[\d. ()+*/%\-]+", text)
        or not re.search(r"[+*/%\-]", text)
    ):
        return None

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            value = node.value
        elif isinstance(node, ast.UnaryOp) and isinstance(
            node.op, (ast.UAdd, ast.USub)
        ):
            value = visit(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        elif isinstance(node, ast.BinOp) and type(node.op) in OPS:
            a, b = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and abs(b) > 12:
                raise ValueError
            value = OPS[type(node.op)](a, b)
        else:
            raise ValueError
        if (
            isinstance(value, complex)
            or abs(value) > 10**18
            or not math.isfinite(value)
        ):
            raise ValueError
        return value

    try:
        value = visit(ast.parse(text, mode="eval").body)
        return f"{text} = **{value if isinstance(value, int) else format(value, '.12g')}**."
    except ZeroDivisionError:
        return "Division by zero is undefined."
    except (SyntaxError, ValueError, OverflowError, RecursionError):
        return None


def topic(text):
    for aliases, description, example in TOPICS:
        if any(re.fullmatch(re.escape(alias), text) for alias in aliases):
            return description, example
    return None


def normalized(s):
    return " ".join(re.findall(r"[\w']+", s.lower()))


def question_topic(question):
    text = normalized(question)
    text = re.sub(r"^(?:please |can you |could you )*", "", text)
    text = re.sub(
        r"^(?:what is |what's |what are |explain |define |tell me about |how does )",
        "",
        text,
    )
    text = re.sub(r" (?:work|in simple (?:words|terms)|to me|simply|please)$", "", text)
    return topic(re.sub(r"^(?:a|an|the) ", "", text))


def answer(query, history, refs):
    if refs:
        question = set(re.findall(r"\w+", query.lower())) - set(
            "what why how which does did is are the of in on to a an me tell give from document".split()
        )
        passages = []
        for i, ref in enumerate(refs, 1):
            sentences = re.split(r"(?<=[.!?])\s+|\n+", ref["text"].strip())
            best = max(
                sentences,
                key=lambda line: len(question & set(re.findall(r"\w+", line.lower()))),
            )
            passages.append(f"{best} [{i}]")
        return "\n\n".join(passages)
    if value := calculate(query):
        return value
    text = normalized(query)
    if text in ("hi", "hello", "hey", "hey nexus", "hello nexus"):
        return "Hi! Ask me a question. Offline, I can explain topics such as AI and robotics, calculate arithmetic, or use a document you attach."
    if re.fullmatch(
        r"(?:please )?(?:(?:can you )?(?:give|show)(?: me)? (?:an?|another) example(?: of (?:that|it))?|(?:an? )?example(?: please)?)",
        text,
    ):
        for turn in reversed(history):
            if turn["role"] == "user" and (entry := question_topic(turn["content"])):
                return entry[1]
        return "An example of which topic?"
    if entry := question_topic(query):
        return entry[0] + "\n\n" + entry[1]
    return "That question is outside my offline reference. For an open-ended answer, connect a chat model in **Models**. If the answer is in a file, attach it and ask again."
