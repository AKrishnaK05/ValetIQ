"""Verify and load native LightGBM research artifacts from a trusted local release."""
from hashlib import sha256
import json
import re

from lightgbm import Booster

from machine_learning.point_in_time import SCHEMA_VERSION


def load_native(directory,kind,label):
    manifest = json.loads((directory/"manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("source")!="synthetic_research" or manifest.get("release_status")!="research_only"
            or manifest.get("feature_schema_version")!=SCHEMA_VERSION):
        raise ValueError("Incompatible research release")
    group = manifest[kind]
    item = group["models"][label]
    filename = item["filename"]
    if not re.fullmatch(r"(demand|eta|departure)-(y30|y60|y120|y15|seconds)\.txt",filename):
        raise ValueError("Invalid native model filename")
    model_path = (directory/filename).resolve()
    if model_path.parent!=directory.resolve():
        raise ValueError("Model path escapes the trusted release")
    content = model_path.read_bytes()
    if sha256(content).hexdigest()!=item["sha256"]:
        raise ValueError("Native model integrity check failed")
    model = Booster(model_str=content.decode("utf-8"))
    if model.feature_name()!=group["features"]:
        raise ValueError("Native model feature contract mismatch")
    return model
