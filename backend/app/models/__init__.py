"""SQLAlchemy models. Importing this package registers every table on Base.metadata."""

from app.models.dataset import DatasetRecord
from app.models.project import Project
from app.models.specification import Dependency, Operation, Parameter, Specification
from app.models.test_session import ExecutionResult, TestCase, TestSession
from app.models.user import User

__all__ = [
    "DatasetRecord",
    "Dependency",
    "ExecutionResult",
    "Operation",
    "Parameter",
    "Project",
    "Specification",
    "TestCase",
    "TestSession",
    "User",
]
