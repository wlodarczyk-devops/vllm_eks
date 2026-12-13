"""Describe workload requests and records without calling AWS or Kubernetes.

Pydantic checks input structure here. Platform permissions are checked separately
by validate_policy in validation.py.
"""

from enum import StrEnum
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DomainModel(BaseModel):
    """Shared rules: reject unknown fields and prevent changes after validation."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class ResourceRequest(DomainModel):
    """Requested GPU count; zero means this request does not need a GPU."""

    # strict=True rejects conversions such as "1" or True to the integer 1.
    gpu: int = Field(default=0, ge=0, strict=True)


class DatasetRef(DomainModel):
    """Point to dataset files and their manifest, rather than loading the data."""

    uri: str
    manifest_uri: str
    format: Literal["parquet", "csv", "jsonl"]
    # This is a version label, not a verified S3 object version or content hash.
    version: str = Field(min_length=1)

    # Pydantic runs this same check for both location fields during construction.
    @field_validator("uri", "manifest_uri")
    @classmethod
    def validate_s3_uri(cls, value: str) -> str:
        """Check URI shape only; bucket permissions are checked by policy."""
        # s3://datasets/public/demo/ -> netloc="datasets", path="/public/demo/"
        parts = urlsplit(value)
        if not value.startswith("s3://"):
            raise ValueError("dataset location must start with s3://")
        if not parts.netloc or not parts.path.strip("/"):
            raise ValueError("dataset location needs a bucket and key")
        if parts.query or parts.fragment:
            raise ValueError("dataset location cannot contain a query or fragment")
        if "@" in parts.netloc or ":" in parts.netloc:
            raise ValueError("dataset location cannot contain credentials or a port")
        if any(char.isspace() for char in value):
            raise ValueError("dataset location cannot contain whitespace")
        # A validator must return the value that Pydantic should store.
        return value


class InferenceSpec(DomainModel):
    """Request a model deployment for generation or classification."""

    type: Literal["inference"]
    name: str = Field(min_length=1)
    namespace: str = Field(min_length=1)
    model: str = Field(min_length=1)
    task: Literal["generation", "classification"] = "generation"
    # Construct a default ResourceRequest for each spec when resources is omitted.
    resources: ResourceRequest = Field(default_factory=ResourceRequest)


class TrainingSpec(DomainModel):
    """Request training using a named recipe and a versioned dataset reference."""

    type: Literal["training"]
    name: str = Field(min_length=1)
    namespace: str = Field(min_length=1)
    model: str = Field(min_length=1)
    recipe: str = Field(min_length=1)  # Identifies the training procedure to use.
    dataset: DatasetRef
    resources: ResourceRequest = Field(default_factory=ResourceRequest)


# A type alias: wherever WorkloadSpec appears, either spec type is accepted.
WorkloadSpec = InferenceSpec | TrainingSpec


class WorkloadState(StrEnum):
    """Allowed status names; transitions between them are not implemented yet."""

    ACCEPTED = "ACCEPTED"
    QUEUED = "QUEUED"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    READY = "READY"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class Workload(DomainModel):
    """Wrap requested intent with an identity and its recorded lifecycle state."""

    # Call uuid4 for each new record when an ID is not supplied.
    id: UUID = Field(default_factory=uuid4)
    # Inspect spec.type to choose InferenceSpec or TrainingSpec when parsing data.
    spec: WorkloadSpec = Field(discriminator="type")
    # This default labels a local record; constructing it does not submit a job.
    state: WorkloadState = WorkloadState.ACCEPTED
