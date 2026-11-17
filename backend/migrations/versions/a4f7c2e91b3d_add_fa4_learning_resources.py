"""Add FA4 learning-resource catalog and student feedback.

Revision ID: a4f7c2e91b3d
Revises: 61bb8a94db37

Seeds a curated catalog of public resources. Every URL was checked
to load (HTTP 200) on November 12, 2026. Existing tables are unchanged.
"""

from typing import Sequence, Union
from uuid import NAMESPACE_URL, uuid5

from alembic import op
import sqlalchemy as sa

revision: str = "a4f7c2e91b3d"
down_revision: Union[str, Sequence[str], None] = "61bb8a94db37"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# (title, url, provider, format, topics, description, difficulty, general)
SEED_RESOURCES = [
    ("The Python Tutorial", "https://docs.python.org/3/tutorial/",
     "Python Software Foundation", "documentation",
     ["python", "programming basics", "functions", "loops"],
     "Official walkthrough of Python syntax, data structures and modules.", 1, False),
    ("MIT 6.0001 Intro to Computer Science and Programming in Python",
     "https://ocw.mit.edu/courses/6-0001-introduction-to-computer-science-and-programming-in-python-fall-2016/",
     "MIT OpenCourseWare", "course",
     ["python", "programming basics", "recursion", "algorithms"],
     "Full intro course with lecture videos, notes and problem sets.", 2, False),
    ("CS50x Introduction to Computer Science", "https://cs50.harvard.edu/x/",
     "Harvard University", "course",
     ["programming basics", "c", "python", "sql", "data structures", "algorithms"],
     "Harvard's free intro course covering C, Python, SQL and web basics.", 2, False),
    ("CS50 on YouTube", "https://www.youtube.com/@cs50",
     "Harvard University", "video",
     ["programming basics", "data structures", "algorithms", "sql"],
     "Recorded CS50 lectures and shorts on core computer science topics.", 2, False),
    ("Khan Academy Algorithms", "https://www.khanacademy.org/computing/computer-science/algorithms",
     "Khan Academy", "course",
     ["algorithms", "binary search", "sorting", "recursion", "graphs", "big o"],
     "Interactive unit on searching, sorting, recursion and graph algorithms.", 2, False),
    ("Recursion", "https://www.khanacademy.org/computing/computer-science/algorithms/recursive-algorithms/a/recursion",
     "Khan Academy", "article",
     ["recursion", "base case", "algorithms"],
     "Explains recursive thinking with base cases and worked examples.", 2, False),
    ("Binary Search", "https://www.khanacademy.org/computing/computer-science/algorithms/binary-search/a/binary-search",
     "Khan Academy", "article",
     ["binary search", "searching", "algorithms"],
     "Step-by-step explanation of binary search on sorted data.", 2, False),
    ("Divide and Conquer Algorithms", "https://www.khanacademy.org/computing/computer-science/algorithms/merge-sort/a/divide-and-conquer-algorithms",
     "Khan Academy", "article",
     ["merge sort", "sorting", "divide and conquer", "recursion"],
     "Introduces divide and conquer through merge sort.", 3, False),
    ("Representing Graphs", "https://www.khanacademy.org/computing/computer-science/algorithms/graph-representation/a/representing-graphs",
     "Khan Academy", "article",
     ["graphs", "adjacency list", "adjacency matrix", "data structures"],
     "Compares edge lists, adjacency matrices and adjacency lists.", 3, False),
    ("MIT 6.006 Introduction to Algorithms", "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/",
     "MIT OpenCourseWare", "course",
     ["algorithms", "data structures", "sorting", "graphs", "dynamic programming", "hashing"],
     "University algorithms course with lectures, notes and problem sets.", 4, False),
    ("VisuAlgo", "https://visualgo.net/en",
     "VisuAlgo", "practice",
     ["data structures", "sorting", "linked list", "trees", "graphs", "hashing", "heaps"],
     "Animated, step-through visualizations of data structures and algorithms.", 2, False),
    ("CSES Problem Set", "https://cses.fi/problemset/",
     "CSES", "practice",
     ["algorithms", "dynamic programming", "graphs", "sorting", "competitive programming"],
     "Graded algorithm problems with an online judge.", 4, False),
    ("SQL Tutorial", "https://www.w3schools.com/sql/",
     "W3Schools", "practice",
     ["sql", "databases", "queries", "select"],
     "Short SQL lessons with an in-browser editor to try each query.", 1, False),
    ("SQL Joins", "https://www.w3schools.com/sql/sql_join.asp",
     "W3Schools", "article",
     ["sql", "joins", "databases"],
     "Inner, left, right and full joins with runnable examples.", 2, False),
    ("PostgreSQL Tutorial", "https://www.postgresql.org/docs/current/tutorial.html",
     "PostgreSQL Global Development Group", "documentation",
     ["sql", "postgresql", "databases", "transactions"],
     "Official PostgreSQL introduction to tables, queries and transactions.", 2, False),
    ("JavaScript Guide", "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide",
     "MDN Web Docs", "documentation",
     ["javascript", "web development", "functions", "promises", "async"],
     "MDN's guide to JavaScript syntax, functions, objects and async code.", 2, False),
    ("CSS Styling Basics", "https://developer.mozilla.org/en-US/docs/Learn_web_development/Core/Styling_basics",
     "MDN Web Docs", "article",
     ["css", "web development", "styling", "layout"],
     "Core CSS lessons on selectors, the box model and layout.", 1, False),
    ("Structuring Content with HTML", "https://developer.mozilla.org/en-US/docs/Learn_web_development/Core/Structuring_content",
     "MDN Web Docs", "article",
     ["html", "web development", "accessibility"],
     "Lessons on semantic HTML, forms and accessible page structure.", 1, False),
    ("TypeScript Handbook", "https://www.typescriptlang.org/docs/handbook/intro.html",
     "Microsoft", "documentation",
     ["typescript", "javascript", "types", "web development"],
     "Official handbook on TypeScript's type system.", 3, False),
    ("React Learn", "https://react.dev/learn",
     "Meta", "documentation",
     ["react", "javascript", "components", "hooks", "web development"],
     "Official React docs on components, state, effects and hooks.", 2, False),
    ("FastAPI Tutorial", "https://fastapi.tiangolo.com/tutorial/",
     "FastAPI", "documentation",
     ["fastapi", "python", "rest api", "web development"],
     "Step-by-step guide to building REST APIs with FastAPI.", 3, False),
    ("Learn Java", "https://dev.java/learn/",
     "Oracle", "documentation",
     ["java", "programming basics", "object oriented programming", "classes"],
     "Official Java tutorials from language basics to collections.", 2, False),
    ("The Java Tutorials", "https://docs.oracle.com/javase/tutorial/",
     "Oracle", "documentation",
     ["java", "object oriented programming", "generics", "collections"],
     "Classic Oracle tutorials on Java language features and APIs.", 2, False),
    ("Design Patterns", "https://refactoring.guru/design-patterns",
     "Refactoring.Guru", "article",
     ["design patterns", "object oriented programming", "software design", "uml"],
     "Illustrated catalog of the classic design patterns with code examples.", 3, False),
    ("Pro Git Book", "https://git-scm.com/book/en/v2",
     "Git Project", "documentation",
     ["git", "version control", "branching"],
     "The official free book on Git, from basics to branching workflows.", 2, False),
    ("Learn Git Branching", "https://learngitbranching.js.org/",
     "Learn Git Branching", "practice",
     ["git", "version control", "branching", "merging", "rebase"],
     "Interactive puzzles for practicing branching, merging and rebasing.", 2, False),
    ("Docker Get Started", "https://docs.docker.com/get-started/",
     "Docker", "documentation",
     ["docker", "containers", "devops", "deployment"],
     "Official intro to images, containers and Docker Compose.", 3, False),
    ("AWS Getting Started", "https://aws.amazon.com/getting-started/",
     "Amazon Web Services", "documentation",
     ["aws", "cloud computing", "deployment"],
     "AWS hands-on tutorials for core cloud services.", 3, False),
    ("OWASP Top Ten", "https://owasp.org/www-project-top-ten/",
     "OWASP Foundation", "article",
     ["web security", "security", "authentication", "injection"],
     "The standard list of the most critical web application security risks.", 3, False),
    ("scikit-learn Getting Started", "https://scikit-learn.org/stable/getting_started.html",
     "scikit-learn", "documentation",
     ["machine learning", "python", "classification", "regression"],
     "Quick tour of fitting, predicting and evaluating models in scikit-learn.", 3, False),
    ("Machine Learning Specialization", "https://www.coursera.org/specializations/machine-learning-introduction",
     "Coursera / DeepLearning.AI", "course",
     ["machine learning", "neural networks", "regression", "classification"],
     "Beginner-friendly machine learning specialization taught by Andrew Ng.", 3, False),
    ("Kaggle Learn", "https://www.kaggle.com/learn",
     "Kaggle", "practice",
     ["machine learning", "data science", "python", "pandas"],
     "Short hands-on courses in Python, pandas and machine learning.", 2, False),
    ("3Blue1Brown", "https://www.youtube.com/@3blue1brown",
     "3Blue1Brown", "video",
     ["linear algebra", "calculus", "neural networks", "math"],
     "Visual video explanations of linear algebra, calculus and neural networks.", 3, False),
    ("Khan Academy Linear Algebra", "https://www.khanacademy.org/math/linear-algebra",
     "Khan Academy", "course",
     ["linear algebra", "matrices", "vectors", "math"],
     "Videos and exercises on vectors, matrices and transformations.", 3, False),
    ("Khan Academy Statistics and Probability", "https://www.khanacademy.org/math/statistics-probability",
     "Khan Academy", "course",
     ["statistics", "probability", "math", "data analysis"],
     "Videos and practice on descriptive statistics and probability.", 2, False),
    ("Khan Academy Calculus 1", "https://www.khanacademy.org/math/calculus-1",
     "Khan Academy", "course",
     ["calculus", "derivatives", "limits", "math"],
     "Videos and practice on limits, derivatives and their applications.", 3, False),
    ("MIT 6.042J Mathematics for Computer Science", "https://ocw.mit.edu/courses/6-042j-mathematics-for-computer-science-fall-2010/",
     "MIT OpenCourseWare", "course",
     ["discrete math", "proofs", "graph theory", "probability", "math"],
     "Discrete math for computer science: proofs, graphs and counting.", 4, False),
    ("freeCodeCamp on YouTube", "https://www.youtube.com/@freecodecamp",
     "freeCodeCamp", "video",
     ["programming basics", "web development", "python", "javascript"],
     "Long-form free video courses on programming and web development.", 2, False),
    # General fallback resources (not topic-specific)
    ("Learning How to Learn", "https://www.coursera.org/learn/learning-how-to-learn",
     "Coursera / Deep Teaching Solutions", "course",
     ["study skills", "learning strategies"],
     "Evidence-based techniques for studying, memory and avoiding procrastination.", 1, True),
    ("Crash Course on YouTube", "https://www.youtube.com/@crashcourse",
     "Crash Course", "video",
     ["study skills", "general education"],
     "Short, clear video series across many subjects, including study skills.", 1, True),
    ("Khan Academy", "https://www.khanacademy.org/",
     "Khan Academy", "course",
     ["general education", "math", "computing"],
     "Free lessons and practice across math, science and computing.", 1, True),
    ("MIT OpenCourseWare", "https://ocw.mit.edu/",
     "MIT OpenCourseWare", "course",
     ["general education", "computer science", "math"],
     "Free MIT course materials across most university subjects.", 3, True),
    ("freeCodeCamp Curriculum", "https://www.freecodecamp.org/learn/",
     "freeCodeCamp", "practice",
     ["general education", "web development", "programming basics"],
     "Free self-paced coding curriculum with projects and certifications.", 1, True),
]


def upgrade() -> None:
    """Create the catalog and feedback tables, then seed the catalog."""

    resources = op.create_table(
        "learning_resources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("format", sa.String(length=20), nullable=False),
        sa.Column("topics", sa.JSON(), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("difficulty", sa.SmallInteger(), nullable=False),
        sa.Column("is_general", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_learning_resources")),
        sa.UniqueConstraint("url", name=op.f("uq_learning_resources_url")),
        sa.CheckConstraint(
            "difficulty BETWEEN 1 AND 5",
            name=op.f("ck_learning_resources_difficulty_range"),
        ),
        sa.CheckConstraint(
            "url LIKE 'https://%'",
            name=op.f("ck_learning_resources_url_https"),
        ),
    )

    op.create_table(
        "resource_feedback",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("helpful", sa.Boolean(), nullable=False),
        sa.Column("topic", sa.String(length=200), nullable=False),
        sa.Column("comment", sa.String(length=500), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_resource_feedback")),
        sa.UniqueConstraint(
            "student_id", "resource_id",
            name="uq_resource_feedback_student_resource",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["students.id"],
            name=op.f("fk_resource_feedback_student_id_students"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["resource_id"], ["learning_resources.id"],
            name=op.f("fk_resource_feedback_resource_id_learning_resources"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        op.f("ix_resource_feedback_student_id"),
        "resource_feedback", ["student_id"], unique=False,
    )

    op.bulk_insert(
        resources,
        [
            {
                "id": uuid5(NAMESPACE_URL, url),
                "title": title,
                "url": url,
                "provider": provider,
                "format": fmt,
                "topics": topics,
                "description": description,
                "difficulty": difficulty,
                "is_general": general,
                "is_active": True,
            }
            for (
                title, url, provider, fmt, topics,
                description, difficulty, general,
            ) in SEED_RESOURCES
        ],
    )


def downgrade() -> None:
    """Remove only FA4 tables; other data is untouched."""

    op.drop_index(
        op.f("ix_resource_feedback_student_id"), table_name="resource_feedback"
    )
    op.drop_table("resource_feedback")
    op.drop_table("learning_resources")
