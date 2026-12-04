"""The BPMN model shown in the UI and the process the API runs must not drift apart."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from app import domain

BPMN_FILE = Path(__file__).resolve().parents[2] / "frontend" / "public" / "bpmn" / "invoice-idp.bpmn"
NS = {"bpmn": "http://www.omg.org/spec/BPMN/20100524/MODEL", "zeebe": "http://camunda.org/schema/zeebe/1.0"}


@pytest.fixture(scope="module")
def process():
    return ET.parse(BPMN_FILE).getroot().find("bpmn:process", NS)


def flows(process) -> set[tuple[str, str]]:
    return {(f.get("sourceRef"), f.get("targetRef")) for f in process.findall("bpmn:sequenceFlow", NS)}


@pytest.mark.parametrize(
    "path",
    [
        domain.PATH_STRAIGHT_THROUGH,
        domain.PATH_TO_REVIEW + domain.PATH_AFTER_APPROVAL,
        domain.PATH_TO_REVIEW + domain.PATH_AFTER_REJECTION,
    ],
)
def test_every_recorded_path_follows_sequence_flows(process, path):
    ids = {element.get("id") for element in process}
    assert set(path) <= ids
    assert all(step in flows(process) for step in zip(path, path[1:], strict=False))


def test_model_is_ready_for_camunda_8(process):
    assert process.get("isExecutable") == "true"
    job_types = {t.get("type") for t in process.iterfind(".//zeebe:taskDefinition", NS)}
    assert {"idp-classify", "idp-extract", "idp-validate", "erp-post-invoice"} == job_types
    assert process.find("bpmn:userTask/bpmn:extensionElements/zeebe:userTask", NS) is not None
