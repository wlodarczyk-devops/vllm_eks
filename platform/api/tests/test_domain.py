"""Local examples of accepted and rejected input; no real infrastructure needed."""

import pytest
from pydantic import ValidationError

from ai_platform_api.domain import (
    DatasetRef,
    InferenceSpec,
    ResourceRequest,
    TrainingSpec,
    Workload,
    WorkloadState,
)
from ai_platform_api.validation import WorkloadPolicy, validate_policy


def test_resource_request_rejects_negative_gpu_count():
    # This test fails if construction succeeds instead of raising ValidationError.
    with pytest.raises(ValidationError):
        ResourceRequest(gpu=-1)


# pytest runs this function once for each listed value.
@pytest.mark.parametrize("gpu", [0, 1, 2])
def test_resource_request_accepts_nonnegative_integers(gpu):
    assert ResourceRequest(gpu=gpu).gpu == gpu


@pytest.mark.parametrize("gpu", [True, 1.5, "1"])
def test_resource_request_rejects_nonintegers(gpu):
    with pytest.raises(ValidationError):
        ResourceRequest(gpu=gpu)


# Fixtures provide reusable input; pytest injects them by argument name.
# For example, test_defaults_and_workload_identity(inference) receives this object.
@pytest.fixture
def inference():
    return InferenceSpec(
        type="inference", name="demo", namespace="ml", model="demo-model"
    )


@pytest.fixture
def dataset():
    return DatasetRef(
        uri="s3://datasets/public/demo/v1/",
        manifest_uri="s3://datasets/public/demo/v1/manifest.json",
        format="parquet", version="v1",
    )


@pytest.fixture
def training(dataset):
    return TrainingSpec(
        type="training", name="train", namespace="ml", model="demo-model",
        recipe="demo-recipe", dataset=dataset,
    )


@pytest.fixture
def policy():
    # These are local test values, not actual AWS bucket or deployment settings.
    return WorkloadPolicy(
        max_gpu=2,
        allowed_models=frozenset({"demo-model"}),
        allowed_namespaces=frozenset({"ml"}),
        dataset_locations=(("datasets", "public/demo/"),),
    )


def test_defaults_and_workload_identity(inference):
    first = Workload(spec=inference)
    second = Workload(spec=inference)
    assert inference.resources.gpu == 0
    assert inference.task == "generation"
    assert first.state == WorkloadState.ACCEPTED
    assert first.id != second.id
    assert Workload.model_validate_json(first.model_dump_json()) == first


def test_inference_round_trips_through_json(inference):
    # Serialization produces JSON text; validation reconstructs the typed record.
    workload = Workload(spec=inference)
    assert Workload.model_validate_json(workload.model_dump_json()) == workload


def test_training_round_trips_through_json(training):
    workload = Workload(spec=training)
    assert Workload.model_validate_json(workload.model_dump_json()) == workload


@pytest.mark.parametrize("kind", ["unknown", "batch_inference", None])
def test_invalid_discriminator_is_rejected(kind):
    with pytest.raises(ValidationError):
        Workload.model_validate({"spec": {"type": kind}})


def test_missing_discriminator_is_rejected(inference):
    data = inference.model_dump()
    del data["type"]
    with pytest.raises(ValidationError):
        Workload.model_validate({"spec": data})


def test_request_cannot_supply_trusted_policy(inference):
    # A caller cannot grant permissions by adding allowlist fields to the spec.
    data = inference.model_dump()
    data["allowed_models"] = ["anything"]
    with pytest.raises(ValidationError):
        Workload.model_validate({"spec": data})


@pytest.mark.parametrize("task", ["generation", "classification"])
def test_supported_inference_tasks(inference, task):
    # ** copies dictionary entries; the later task entry replaces the old value.
    assert InferenceSpec.model_validate({**inference.model_dump(), "task": task}).task == task


def test_embedding_is_not_an_external_task(inference):
    with pytest.raises(ValidationError):
        InferenceSpec.model_validate({**inference.model_dump(), "task": "embedding"})


@pytest.mark.parametrize("field", ["uri", "manifest_uri"])
# Stacked parametrization checks every URI below against both fields above.
@pytest.mark.parametrize("uri", [
    "https://datasets/public/demo/v1/", "s3:///public/demo/", "s3://datasets/",
    "s3://datasets/public/demo?token=x", "s3://datasets/public/demo#fragment",
    "s3://user@datasets/public/demo", "s3://datasets:123/public/demo",
    "s3://datasets/public/demo with spaces",
])
def test_malformed_dataset_locations(dataset, field, uri):
    with pytest.raises(ValidationError):
        DatasetRef.model_validate({**dataset.model_dump(), field: uri})


@pytest.mark.parametrize("field,value", [("version", ""), ("format", "pickle")])
def test_invalid_dataset_metadata(dataset, field, value):
    with pytest.raises(ValidationError):
        DatasetRef.model_validate({**dataset.model_dump(), field: value})


def test_training_requires_dataset(training):
    data = training.model_dump()
    del data["dataset"]
    with pytest.raises(ValidationError):
        TrainingSpec.model_validate(data)


@pytest.mark.parametrize("gpu", [0, 2])
def test_policy_accepts_gpu_boundaries(inference, policy, gpu):
    spec = InferenceSpec.model_validate({**inference.model_dump(), "resources": {"gpu": gpu}})
    assert validate_policy(spec, policy) is None


@pytest.mark.parametrize("update,error", [
    ({"resources": {"gpu": 3}}, "GPU"),
    ({"model": "other-model"}, "model"),
    ({"namespace": "other-namespace"}, "namespace"),
])
def test_policy_denies_disallowed_requests(inference, policy, update, error):
    spec = InferenceSpec.model_validate({**inference.model_dump(), **update})
    # match also checks that the exception message identifies the denied setting.
    with pytest.raises(ValueError, match=error):
        validate_policy(spec, policy)


def test_policy_accepts_training_without_mutation(training, policy):
    before = training.model_dump_json()
    assert validate_policy(training, policy) is None
    assert training.model_dump_json() == before


@pytest.mark.parametrize("field", ["uri", "manifest_uri"])
@pytest.mark.parametrize("uri", [
    "s3://other/public/demo/v1/",
    "s3://datasets.evil/public/demo/v1/",
    "s3://datasets/public/demo-evil/v1/",
    "s3://datasets/private/demo/v1/",
])
def test_policy_checks_each_location_and_prefix_boundary(training, policy, field, uri):
    data = training.model_dump()
    data["dataset"][field] = uri
    spec = TrainingSpec.model_validate(data)
    with pytest.raises(ValueError, match="buckets/prefixes"):
        validate_policy(spec, policy)


def test_empty_location_allowlist_denies_training(training):
    policy = WorkloadPolicy(2, frozenset({"demo-model"}), frozenset({"ml"}), ())
    with pytest.raises(ValueError, match="buckets/prefixes"):
        validate_policy(training, policy)
