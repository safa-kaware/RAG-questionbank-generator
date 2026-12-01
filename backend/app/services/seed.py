"""Loads a small sample document on startup when the database is empty.

The free cloud server wipes its disk whenever it sleeps, so this makes sure
visitors always have something to try immediately.
"""

import asyncio
import hashlib
import logging
import uuid

from app.config import get_settings
from app.database import get_db, log_activity
from app.services import document_processor

logger = logging.getLogger("documind.seed")
_tasks: set = set()

SAMPLE_NAME = "Sample - Machine Learning Basics.txt"

SAMPLE_TEXT = """# Machine Learning Basics

Machine learning is a field of artificial intelligence in which computers learn patterns from data instead of being programmed with explicit rules. A model is trained on examples and then used to make predictions on new data. The three main types of learning are supervised learning, unsupervised learning, and reinforcement learning.

# Supervised Learning

Supervised learning trains a model on labeled data, where every example has a known correct output. The two main tasks are classification, which predicts a category such as spam or not spam, and regression, which predicts a number such as a house price. Common algorithms include linear regression, logistic regression, decision trees, and support vector machines. An advantage is high accuracy when good labeled data exists. A disadvantage is that labeling data is expensive and time-consuming.

# Unsupervised Learning

Unsupervised learning finds structure in data that has no labels. Clustering groups similar items together, and K-means is a popular clustering algorithm. Dimensionality reduction, such as principal component analysis (PCA), reduces the number of features while keeping most of the information. Applications include customer segmentation, anomaly detection, and data visualization.

# Reinforcement Learning

In reinforcement learning an agent learns by interacting with an environment. It receives rewards for good actions and penalties for bad ones, and it learns a policy that maximizes the total reward over time. Applications include game playing, robotics, and recommendation systems.

# Overfitting and Underfitting

Overfitting happens when a model learns the training data too well, including its noise, and then performs poorly on new data. Underfitting happens when a model is too simple to capture the pattern in the data. Overfitting can be reduced by using more training data, applying regularization, using cross-validation, simplifying the model, or stopping training early.

# Model Evaluation

Models are evaluated on data they have not seen during training. Accuracy is the share of correct predictions. Precision measures how many predicted positives are truly positive, and recall measures how many actual positives were found. The F1 score is the harmonic mean of precision and recall. A confusion matrix shows true positives, false positives, true negatives, and false negatives.
"""


async def seed_sample_document() -> None:
    s = get_settings()
    if not s.seed_sample:
        return
    with get_db() as conn:
        existing = conn.execute("SELECT COUNT(*) AS c FROM documents").fetchone()["c"]
    if existing:
        return

    s.ensure_dirs()
    data = SAMPLE_TEXT.encode("utf-8")
    stored_name = f"{uuid.uuid4().hex}.txt"
    (s.upload_dir / stored_name).write_bytes(data)
    with get_db() as conn:
        doc_id = conn.execute(
            "INSERT INTO documents (original_name, stored_name, file_type, file_size, "
            "file_hash, status) VALUES (?, ?, 'txt', ?, ?, 'processing')",
            (SAMPLE_NAME, stored_name, len(data), hashlib.sha256(data).hexdigest()),
        ).lastrowid
        log_activity(conn, "upload", f"Loaded sample document {SAMPLE_NAME}")

    task = asyncio.create_task(document_processor.process_document(doc_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    logger.info("Sample document queued for processing (id=%s)", doc_id)