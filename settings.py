from pathlib import Path
import tomllib


def config():
    path = Path(__file__).resolve().with_name("config.toml")
    with path.open("rb") as fp:
        return tomllib.load(fp)


def account():
    name = config().get("account", "").strip()
    if not name or name == "YOUR_AUTODL_DISPLAY_NAME":
        raise ValueError(
            "Set account in config.toml to the complete AutoDL display name"
        )
    return name


def enabled():
    return config().get("enable_power_actions") is True
