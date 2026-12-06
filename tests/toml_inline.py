"""Écriture TOML minimale pour les fixtures : tomllib ne fait que lire."""

import json


def dumps(payload: dict) -> str:
    """Rend un dict en TOML, valeurs en ligne ; None n'est pas représentable."""

    lines = [f"{_key(key)} = {_value(value)}" for key, value in payload.items()]

    return "\n".join(lines) + "\n"


def _key(key: str) -> str:
    return json.dumps(key, ensure_ascii=False)  # clé entre guillemets, toujours valide


def _value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ", ".join(_value(item) for item in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_key(key)} = {_value(item)}" for key, item in value.items()) + "}"
    raise TypeError(f"TOML : type non représentable {type(value).__name__}")


if __name__ == "__main__":
    import tomllib

    sample = {"mcps": [{"id": "a", "ok": True, "n": 3, "tools": [{"name": "é\"\n"}], "mixed": [{"label": "x"}, 3]}]}
    assert tomllib.loads(dumps(sample)) == sample
