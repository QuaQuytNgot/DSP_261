"""Submission metadata and filenames shared by the runner and scorer."""

from dataclasses import asdict, dataclass
from pathlib import Path


INTERFACE_VERSIONS = ("0.2.3", "0.2.4")


@dataclass(frozen=True)
class SubmissionInfo:
    team: str
    method_name: str
    uses_rpm: bool
    interface_version: str
    rpm_mode: str = "nominal"

    def as_metadata(self):
        result = asdict(self)
        if self.rpm_mode == "nominal":
            result.pop("rpm_mode")
        return result


def interface_version(config, override=None):
    version = override or config.get("shared_evaluation", {}).get("interface_version", "0.2.4")
    if version not in INTERFACE_VERSIONS:
        raise ValueError(f"Unsupported shared evaluation interface {version!r}")
    return version


def validate_submission(meta, version):
    info = SubmissionInfo(
        team=meta["team"],
        method_name=meta["method_name"],
        uses_rpm=meta["uses_rpm"],
        interface_version=meta["interface_version"],
        rpm_mode=meta.get("rpm_mode", "nominal"),
    )
    for key in ("team", "method_name"):
        value = getattr(info, key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Submission meta.{key} must be a non-empty string")
    if not isinstance(info.uses_rpm, bool):
        raise ValueError("Submission meta.uses_rpm must be boolean")
    if info.interface_version != version and (version, info.interface_version) != ("0.2.4", "0.2.3"):
        raise ValueError(f"Submission interface {info.interface_version!r} does not match {version!r}")
    if info.rpm_mode not in ("nominal", "degraded") or (info.rpm_mode == "degraded" and not info.uses_rpm):
        raise ValueError("A degraded RPM submission must declare uses_rpm=true")
    return info


def find_inputs(directory):
    paths = sorted(path for path in directory.rglob("*_input.npz") if path.is_file())
    if not paths:
        raise ValueError(f"No *_input.npz files found under {directory}")
    return paths


def output_filename(input_path, metadata):
    name = input_path.name.removesuffix("_input.npz") + ".npz"
    case = metadata.get("case")
    if not case:
        return Path(name)
    if not isinstance(case, str) or case in (".", "..") or Path(case).name != case or "\\" in case:
        raise ValueError("Input meta.case must be a single directory name")
    return Path(case) / name
