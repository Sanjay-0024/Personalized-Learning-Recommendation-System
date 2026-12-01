"""
Course catalogue: courses -> lessons -> (lesson video, notes, topic-specific quiz).

Every lesson has:
  * a narrated explainer video (backend/scripts/generate_lesson_videos.py builds
    them into frontend/public/videos/<slug>.mp4 and records their length in
    app/video_manifest.json)
  * a quiz whose questions are written for THAT topic only (5 each)

To use a different video (e.g. a YouTube lesson) for any lesson just add it to
VIDEO_URL_OVERRIDES below - e.g. {"python-loops": "https://youtu.be/XXXXXXXXXXX"}.
The player accepts YouTube links and plain .mp4/.webm URLs.
"""
import json
import random
from pathlib import Path

from app.models import DifficultyEnum, ResourceTypeEnum

B, I, A = DifficultyEnum.beginner, DifficultyEnum.intermediate, DifficultyEnum.advanced
VID, READ, PRAC = ResourceTypeEnum.video, ResourceTypeEnum.reading, ResourceTypeEnum.practice

VIDEO_URL_OVERRIDES: dict = {}

_MANIFEST_PATH = Path(__file__).with_name("video_manifest.json")
try:
    VIDEO_MANIFEST = json.loads(_MANIFEST_PATH.read_text())
except Exception:
    VIDEO_MANIFEST = {}


def video_info(slug: str):
    """(url, duration_seconds) for a lesson slug, or (None, 0) if no video."""
    if slug in VIDEO_URL_OVERRIDES:
        return VIDEO_URL_OVERRIDES[slug], int(VIDEO_MANIFEST.get(slug, 0))
    if slug in VIDEO_MANIFEST:
        return f"/videos/{slug}.mp4", int(VIDEO_MANIFEST[slug])
    return None, 0


def Q(text, correct, w1, w2, w3):
    return {"text": text, "correct": correct, "wrong": [w1, w2, w3]}


def build_options(q):
    """Deterministically shuffled options + index of the correct one."""
    options = [q["correct"]] + list(q["wrong"])
    random.Random(q["text"]).shuffle(options)
    return options, options.index(q["correct"])


COURSES = [
    # ------------------------------------------------------------------ PYTHON
    {
        "title": "Python Programming Fundamentals", "subject": "Python", "category": "Programming",
        "difficulty": B, "estimated_hours": 8, "rating": 4.7,
        "description": "Core Python syntax, data types, control flow and functions, built for complete beginners.",
        "lessons": [
            {"title": "Variables & Data Types", "topic": "Variables", "type": VID, "difficulty": B, "minutes": 10,
             "slug": "python-variables",
             "notes": "A variable is a name that refers to a value. Names are case sensitive, may contain letters, digits and underscores, and cannot start with a digit. Use type() to inspect a value and a, b = b, a to swap two variables.",
             "questions": [
                 Q("What is the output of: x = 5; print(x + 2)?", "7", "52", "5", "Error"),
                 Q("Which of these is a valid Python variable name?", "_total_marks", "2nd_score", "total-marks", "for"),
                 Q("Python variable names are:", "Case sensitive", "Case insensitive", "Always uppercase", "Limited to 8 characters"),
                 Q("What does the statement a, b = b, a do?", "Swaps the values of a and b", "Raises an error", "Sets both variables to the same value", "Deletes a and b"),
                 Q("Which built-in function returns the type of a value?", "type()", "typeof()", "datatype()", "kind()"),
             ]},
            {"title": "Working with Data Types", "topic": "Data Types", "type": READ, "difficulty": B, "minutes": 15,
             "slug": "python-data-types",
             "notes": "Core types: int, float, str, bool. Collections: list (ordered, mutable), tuple (ordered, immutable), dict (key-value pairs) and set (unique items). Convert with int(), float() and str(); invalid conversions raise a ValueError.",
             "questions": [
                 Q("Which of these Python data types is immutable?", "tuple", "list", "dict", "set"),
                 Q("What does len('PathWise') return?", "8", "7", "9", "Error"),
                 Q("How many items are in the set {1, 2, 2, 3}?", "3", "4", "2", "It raises an error"),
                 Q("What happens when you run int('abc')?", "A ValueError is raised", "It returns 0", "It returns None", "It returns 'abc'"),
                 Q("Which structure stores key-value pairs?", "dict", "list", "tuple", "set"),
             ]},
            {"title": "Conditional Statements", "topic": "Conditions", "type": VID, "difficulty": B, "minutes": 15,
             "slug": "python-conditions",
             "notes": "if / elif / else choose between actions. Use == to compare, = to assign. Combine tests with and, or, not. Indentation defines the body of each branch. Zero, empty strings, empty lists and None count as False.",
             "questions": [
                 Q("Which operator tests whether two values are equal?", "==", "=", "!=", "=>"),
                 Q("What is printed? x = 7; if x > 10: print('A') elif x > 5: print('B') else: print('C')", "B", "A", "C", "Nothing is printed"),
                 Q("What is the value of (5 > 3) and (2 > 4)?", "False", "True", "None", "Error"),
                 Q("Which keyword handles every case not matched by the earlier if/elif tests?", "else", "otherwise", "default", "finally"),
                 Q("Which value is treated as False in a Python condition?", "0", "'False'", "[0]", "-1"),
             ]},
            {"title": "Loops in Python", "topic": "Loops", "type": VID, "difficulty": B, "minutes": 20,
             "slug": "python-loops",
             "notes": "for loops visit each item of a sequence; range(start, stop, step) generates numbers and never includes stop. while loops repeat while a condition is True. break leaves a loop, continue skips to the next pass.",
             "questions": [
                 Q("What does list(range(3)) produce?", "[0, 1, 2]", "[1, 2, 3]", "[0, 1, 2, 3]", "[3]"),
                 Q("Which loop repeats while a condition remains True?", "while", "for", "if", "def"),
                 Q("What does break do inside a loop?", "Exits the loop immediately", "Skips to the next iteration", "Pauses the loop", "Restarts the loop"),
                 Q("How many times does the body of for i in range(2, 8, 2) run?", "3", "2", "4", "6"),
                 Q("What is wrong with: while True: print('hi') when nothing else is added?", "It loops forever", "It prints only once", "It is a syntax error", "It prints nothing"),
             ]},
            {"title": "Python Loops Practice", "topic": "Loops", "type": PRAC, "difficulty": B, "minutes": 25,
             "slug": "python-loops-practice", "quiz_title": "Loops Practice Quiz",
             "notes": "Practice tracing loops by hand: write down each variable after every pass. range(n) runs n times, nested loops multiply their counts, % gives the remainder (n % 2 == 0 means n is even).",
             "questions": [
                 Q("What is printed? total = 0; for i in range(1, 5): total += i; print(total)", "10", "15", "4", "5"),
                 Q("How many times does the body of for i in range(5) run?", "5", "4", "6", "0"),
                 Q("An outer loop runs 2 times and an inner loop runs 3 times per outer pass. How many times does the inner body run in total?", "6", "5", "3", "2"),
                 Q("What does 7 % 2 evaluate to?", "1", "3", "3.5", "0"),
                 Q("How many times does the letter 'a' appear in 'banana'?", "3", "2", "4", "1"),
             ]},
            {"title": "Writing Functions", "topic": "Functions", "type": VID, "difficulty": I, "minutes": 25,
             "slug": "python-functions",
             "notes": "def defines a function, return sends a value back (no return means None). Parameters are the names in the definition, arguments are the values you pass. Defaults and keyword arguments make calls flexible. Variables created inside a function are local.",
             "questions": [
                 Q("Which keyword defines a function in Python?", "def", "function", "fun", "lambda"),
                 Q("What does a function return if it has no return statement?", "None", "0", "An empty string", "False"),
                 Q("Given def power(base, exp=2): return base ** exp, what is power(4)?", "16", "8", "6", "4"),
                 Q("What is the difference between a parameter and an argument?", "A parameter is the name in the definition; an argument is the value passed in", "There is no difference", "An argument is in the definition; a parameter is passed in", "Parameters only exist for lists"),
                 Q("A variable created inside a function is:", "Local to that function", "Global by default", "Shared with all functions", "Deleted before the function runs"),
             ]},
        ],
    },
    # ---------------------------------------------------------- DATA STRUCTURES
    {
        "title": "Data Structures Essentials", "subject": "Data Structures", "category": "Computer Science",
        "difficulty": I, "estimated_hours": 10, "rating": 4.6,
        "description": "Arrays, linked lists, stacks, queues and trees with hands-on practice problems.",
        "lessons": [
            {"title": "Arrays & Lists", "topic": "Arrays", "type": VID, "difficulty": B, "minutes": 20,
             "slug": "ds-arrays",
             "notes": "Arrays keep items in contiguous memory so index access is O(1). Appending is fast; inserting or deleting in the middle shifts items (O(n)). Linear search is O(n), binary search on a sorted array is O(log n). Slices like nums[1:4] exclude the stop index.",
             "questions": [
                 Q("What is the time complexity of reading an array element by its index?", "O(1)", "O(n)", "O(log n)", "O(n^2)"),
                 Q("What does nums[1:4] return for nums = [10, 20, 30, 40, 50]?", "[20, 30, 40]", "[10, 20, 30, 40]", "[20, 30, 40, 50]", "[20, 30]"),
                 Q("Why is inserting at the start of an array slow?", "All later items must shift", "Memory runs out", "The array must be sorted first", "It needs binary search"),
                 Q("Which search algorithm requires the array to be sorted?", "Binary search", "Linear search", "Both of them", "Neither of them"),
                 Q("What is nums[-1] for nums = [10, 20, 30, 40]?", "40", "10", "30", "Error"),
             ]},
            {"title": "Stacks & Queues", "topic": "Stacks and Queues", "type": VID, "difficulty": I, "minutes": 20,
             "slug": "ds-stacks-queues",
             "notes": "A stack is LIFO (push / pop on the top) - used for undo, the call stack and bracket matching. A queue is FIFO (enqueue at the rear, dequeue from the front) - used for scheduling and breadth-first search. In Python use a list as a stack and collections.deque as a queue.",
             "questions": [
                 Q("Which principle does a stack follow?", "LIFO", "FIFO", "Random access", "Sorted order"),
                 Q("Which data structure is typically used to implement an undo feature?", "Stack", "Queue", "Array only", "Tree"),
                 Q("What does q.popleft() do on a deque used as a queue?", "Removes and returns the front item", "Adds an item to the front", "Removes the last item", "Sorts the queue"),
                 Q("You push 1, 2, 3 onto a stack and then pop once. What is returned?", "3", "2", "1", "Error"),
                 Q("Which structure does breadth-first search use?", "Queue", "Stack", "Heap only", "Hash table"),
             ]},
            {"title": "Linked Lists", "topic": "Linked Lists", "type": READ, "difficulty": I, "minutes": 20,
             "slug": "ds-linked-lists",
             "notes": "A linked list is a chain of nodes; each node stores data and a reference to the next node, and the last node points to None. Inserting at the head is O(1); reaching the k-th item means walking from the head (O(n)). A doubly linked list also stores a previous reference.",
             "questions": [
                 Q("What does each node in a singly linked list store?", "Data and a reference to the next node", "Only data", "Data and its index", "Two data values"),
                 Q("What does the last node's next reference point to?", "None", "The head", "Itself", "The previous node"),
                 Q("What is the time complexity of inserting a node at the head of a linked list?", "O(1)", "O(n)", "O(log n)", "O(n^2)"),
                 Q("Why is reaching the 5th item slower in a linked list than in an array?", "You must traverse from the head", "Nodes are sorted", "Memory is full", "Items are immutable"),
                 Q("Which extra reference does a doubly linked list store in each node?", "A previous reference", "Only the next reference", "A pointer to the head", "A pointer to the tail"),
             ]},
            {"title": "Trees Practice Set", "topic": "Trees", "type": PRAC, "difficulty": A, "minutes": 30,
             "slug": "ds-trees",
             "notes": "A tree has a root, parents, children and leaves. A binary tree node has at most two children. In a binary search tree smaller values go left and larger values go right; an inorder traversal visits values in sorted order. Sorted insertions make a plain BST skewed (O(n)); AVL and red-black trees rebalance.",
             "questions": [
                 Q("What is a node with no children called?", "A leaf", "The root", "A parent", "A branch"),
                 Q("In a binary search tree, where are values smaller than a node stored?", "In its left subtree", "In its right subtree", "Anywhere in the tree", "At the root only"),
                 Q("Which traversal of a binary search tree visits values in sorted order?", "Inorder", "Preorder", "Postorder", "Level order"),
                 Q("What is the maximum number of children of a binary tree node?", "2", "1", "3", "Unlimited"),
                 Q("What happens if you insert already-sorted values into a plain binary search tree?", "It becomes a skewed, chain-like tree", "It stays perfectly balanced", "It becomes a heap", "The insertions fail"),
             ]},
        ],
    },
    # -------------------------------------------------------- MACHINE LEARNING
    {
        "title": "Machine Learning Foundations", "subject": "Machine Learning", "category": "Data Science",
        "difficulty": I, "estimated_hours": 12, "rating": 4.8,
        "description": "Supervised and unsupervised learning concepts, model evaluation, and scikit-learn basics.",
        "lessons": [
            {"title": "Intro to Machine Learning", "topic": "ML Basics", "type": VID, "difficulty": B, "minutes": 20,
             "slug": "ml-basics",
             "notes": "Machine learning finds patterns in data instead of using hand-written rules. Supervised learning uses labelled examples (regression predicts numbers, classification predicts categories); unsupervised learning finds structure without labels (clustering). Always evaluate on a separate test set to detect overfitting.",
             "questions": [
                 Q("In supervised learning, the training data contains:", "Inputs and their correct labels", "Only inputs", "Only labels", "Random noise"),
                 Q("Predicting a house price is an example of:", "Regression", "Classification", "Clustering", "Dimensionality reduction"),
                 Q("Grouping customers by similar behaviour without any labels is:", "Clustering (unsupervised learning)", "Supervised classification", "Regression", "Reinforcement learning"),
                 Q("Why do we keep a separate test set?", "To evaluate performance on unseen data", "To make training faster", "To increase the amount of data", "To remove outliers"),
                 Q("A model that performs very well on training data but poorly on new data is:", "Overfit", "Underfit", "Well-calibrated", "Unsupervised"),
             ]},
            {"title": "Regression Models", "topic": "Regression", "type": VID, "difficulty": I, "minutes": 25,
             "slug": "ml-regression",
             "notes": "Regression predicts a continuous value. Linear regression fits y = m x + b by least squares, minimising the sum of squared residuals. R-squared tells how much variance the model explains. In scikit-learn: LinearRegression().fit(X, y) then .predict(X).",
             "questions": [
                 Q("Which task is a regression problem?", "Predicting a house price", "Detecting spam email", "Recognising a handwritten digit", "Grouping similar customers"),
                 Q("In the line y = m x + b, what does b represent?", "The intercept", "The slope", "The residual", "The error rate"),
                 Q("What does ordinary least squares minimise?", "The sum of squared residuals", "The number of features", "The slope", "The R-squared value"),
                 Q("Which scikit-learn call trains a LinearRegression model?", "model.fit(X, y)", "model.predict(X)", "model.score(X)", "model.train(X)"),
                 Q("An R-squared value close to 1 means:", "The model explains most of the variance", "The model explains almost none of the variance", "The model has no intercept", "The data is unlabeled"),
             ]},
            {"title": "Classification Practice", "topic": "Classification", "type": PRAC, "difficulty": I, "minutes": 25,
             "slug": "ml-classification",
             "notes": "Classification predicts a category (binary or multi-class). Logistic regression, k-nearest neighbours, decision trees, random forests and SVMs all share scikit-learn's fit / predict interface. predict_proba gives class probabilities; 0.5 is the usual default threshold.",
             "questions": [
                 Q("Which of these is a classification task?", "Deciding whether an email is spam", "Predicting tomorrow's temperature", "Estimating a salary", "Forecasting next month's sales"),
                 Q("Logistic regression is mainly used for:", "Classification", "Regression of continuous values", "Clustering", "Dimensionality reduction"),
                 Q("In k-nearest neighbours, how is the class of a new point decided?", "By a majority vote of its k closest points", "By the single farthest point", "By the average of all points", "By random choice"),
                 Q("A very deep decision tree is most likely to:", "Overfit the training data", "Underfit the training data", "Run faster", "Ignore the features"),
                 Q("What is the common default probability threshold for a binary classifier?", "0.5", "0.1", "0.9", "1.0"),
             ]},
            {"title": "Model Evaluation Metrics", "topic": "Model Evaluation", "type": READ, "difficulty": A, "minutes": 25,
             "slug": "ml-evaluation",
             "notes": "Accuracy can mislead on imbalanced data. The confusion matrix counts TP, FP, FN, TN. Precision = TP/(TP+FP), recall = TP/(TP+FN), F1 = 2PR/(P+R). Use cross-validation, and MAE / RMSE / R-squared for regression. Never tune on the test set.",
             "questions": [
                 Q("Precision is defined as:", "TP / (TP + FP)", "TP / (TP + FN)", "TN / (TN + FP)", "(TP + TN) / all predictions"),
                 Q("Recall measures:", "How many of the actual positives were found", "How many flagged items were truly positive", "Overall accuracy", "The number of features used"),
                 Q("Why can accuracy mislead on imbalanced data?", "A model can score high by always predicting the majority class", "Accuracy cannot be computed", "It ignores every prediction", "It only works for regression"),
                 Q("A model has precision 0.8 and recall 0.5. Its F1 score is closest to:", "0.62", "0.40", "0.50", "0.80"),
                 Q("Which metric is typically used to evaluate regression models?", "RMSE", "F1 score", "Confusion matrix", "Precision"),
             ]},
        ],
    },
    # -------------------------------------------------------------- STATISTICS
    {
        "title": "Statistics for Data Analysis", "subject": "Statistics", "category": "Data Science",
        "difficulty": B, "estimated_hours": 6, "rating": 4.5,
        "description": "Descriptive statistics, probability, and hypothesis testing for data-driven decisions.",
        "lessons": [
            {"title": "Mean, Median & Mode", "topic": "Descriptive Stats", "type": VID, "difficulty": B, "minutes": 15,
             "slug": "stats-descriptive",
             "notes": "Mean = sum / count (pulled by outliers). Median = middle value of sorted data (average the two middle values when the count is even; resistant to outliers). Mode = most frequent value. Range = max - min; standard deviation measures typical distance from the mean.",
             "questions": [
                 Q("What is the mean of 2, 4, 4, 6, 9?", "5", "4", "5.5", "6"),
                 Q("What is the median of 2, 4, 6, 8?", "5", "4", "6", "20"),
                 Q("What is the mode of 1, 3, 3, 3, 7, 9?", "3", "1", "7", "9"),
                 Q("Which measure is least affected by an extreme outlier?", "Median", "Mean", "Sum", "Range"),
                 Q("What is the range of 2, 4, 4, 6, 9?", "7", "5", "9", "13"),
             ]},
            {"title": "Probability Basics", "topic": "Probability", "type": VID, "difficulty": B, "minutes": 20,
             "slug": "stats-probability",
             "notes": "Probability lies between 0 and 1: favourable outcomes / total outcomes. P(not A) = 1 - P(A). For independent events P(A and B) = P(A) x P(B). Conditional probability P(A|B) = P(A and B) / P(B); drawing without replacement changes the odds.",
             "questions": [
                 Q("What is the probability of rolling an even number on a fair six-sided die?", "1/2", "1/6", "1/3", "2/3"),
                 Q("If P(rain) = 0.3, what is P(no rain)?", "0.7", "0.3", "0.5", "1.3"),
                 Q("Two independent events have probabilities 0.5 and 0.4. What is the probability that both occur?", "0.2", "0.9", "0.1", "0.45"),
                 Q("A probability value can never be:", "1.5", "0", "1", "0.5"),
                 Q("A bag has 3 red and 2 blue marbles. One red marble is drawn and not replaced. What is P(next marble is red)?", "1/2", "3/5", "2/5", "3/4"),
             ]},
            {"title": "Hypothesis Testing", "topic": "Hypothesis Testing", "type": READ, "difficulty": I, "minutes": 25,
             "slug": "stats-hypothesis",
             "notes": "H0 (null) says there is no effect; H1 says there is. The p-value is the probability of data this extreme if H0 were true. If p < alpha (commonly 0.05) reject H0, otherwise fail to reject it. Type I error = rejecting a true H0; Type II error = missing a false H0.",
             "questions": [
                 Q("What does the null hypothesis (H0) usually state?", "There is no effect or no difference", "There is a significant effect", "The sample is biased", "The p-value is zero"),
                 Q("If p = 0.03 and alpha = 0.05, what is the decision?", "Reject H0", "Fail to reject H0", "Accept H1 with certainty", "Collect a smaller sample"),
                 Q("A Type I error occurs when you:", "Reject a true null hypothesis", "Fail to reject a false null hypothesis", "Use a small sample", "Choose alpha = 0"),
                 Q("A small p-value indicates:", "Strong evidence against H0", "Strong evidence for H0", "No evidence at all", "A large sample"),
                 Q("The significance level (alpha) most commonly used is:", "0.05", "0.5", "0.005", "5"),
             ]},
        ],
    },
    # ------------------------------------------------------------- MATHEMATICS
    {
        "title": "Mathematics for Computer Science", "subject": "Mathematics", "category": "Mathematics",
        "difficulty": B, "estimated_hours": 9, "rating": 4.4,
        "description": "Discrete math, algebra and logic foundations that underpin every CS topic.",
        "lessons": [
            {"title": "Algebra Refresher", "topic": "Algebra", "type": VID, "difficulty": B, "minutes": 20,
             "slug": "math-algebra",
             "notes": "Solve linear equations by doing the same thing to both sides. Expand brackets by multiplying every term; (a + b)^2 = a^2 + 2ab + b^2. Factorising reverses expanding. Quadratics ax^2 + bx + c = 0 can be factorised or solved with the quadratic formula.",
             "questions": [
                 Q("Solve for x: 2x + 5 = 17", "x = 6", "x = 5", "x = 11", "x = 12"),
                 Q("Expand 3(x + 4).", "3x + 12", "3x + 4", "x + 12", "3x + 7"),
                 Q("Factorise x^2 + 5x + 6.", "(x + 2)(x + 3)", "(x + 1)(x + 6)", "(x - 2)(x - 3)", "(x + 5)(x + 1)"),
                 Q("What are the solutions of x^2 - 5x + 6 = 0?", "x = 2 or x = 3", "x = 1 or x = 6", "x = -2 or x = -3", "x = 5 or x = 6"),
                 Q("What is (x + 2)^2 when expanded?", "x^2 + 4x + 4", "x^2 + 4", "x^2 + 2x + 4", "x^2 + 4x + 2"),
             ]},
            {"title": "Set Theory & Logic", "topic": "Logic", "type": READ, "difficulty": B, "minutes": 20,
             "slug": "math-logic",
             "notes": "A set is an unordered collection of distinct elements. Union = in either set, intersection = in both, difference = in A but not B. A proposition is a statement that is true or false. p -> q is false only when p is true and q is false. De Morgan: not(p and q) = (not p) or (not q).",
             "questions": [
                 Q("If A = {1, 2, 3} and B = {3, 4}, what is the intersection of A and B?", "{3}", "{1, 2, 3, 4}", "{1, 2}", "{4}"),
                 Q("For the same sets, what is the union of A and B?", "{1, 2, 3, 4}", "{3}", "{1, 2}", "{1, 2, 3, 3, 4}"),
                 Q("Which of these is a proposition?", "7 is greater than 3", "Close the door", "What time is it?", "x + 1"),
                 Q("The implication p -> q is false only when:", "p is true and q is false", "p is false and q is true", "Both are true", "Both are false"),
                 Q("By De Morgan's law, not(p and q) equals:", "(not p) or (not q)", "(not p) and (not q)", "p or q", "p and (not q)"),
             ]},
            {"title": "Discrete Math Practice", "topic": "Discrete Math", "type": PRAC, "difficulty": I, "minutes": 30,
             "slug": "math-discrete",
             "notes": "Product rule: sequential choices multiply; sum rule: alternatives add. Permutations (order matters): n! and P(n, r) = n!/(n-r)!. Combinations (order does not matter): C(n, r) = n!/(r!(n-r)!). Pigeonhole principle; handshake lemma: sum of degrees = 2 x edges.",
             "questions": [
                 Q("In how many ways can 4 different books be arranged on a shelf?", "24", "16", "12", "4"),
                 Q("What is C(5, 2), the number of ways to choose 2 items from 5?", "10", "20", "5", "25"),
                 Q("A shop sells 3 shirts and 4 trousers. How many different outfits (one shirt and one trouser) are possible?", "12", "7", "16", "24"),
                 Q("Among 13 people, what does the pigeonhole principle guarantee?", "At least two share a birth month", "Everyone has a different birth month", "Exactly one person shares a birth month", "Nobody shares a birth month"),
                 Q("In a graph with 5 edges, the sum of all vertex degrees is:", "10", "5", "15", "25"),
             ]},
        ],
    },
]

ALL_LESSON_SLUGS = [l["slug"] for c in COURSES for l in c["lessons"]]
