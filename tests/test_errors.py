from clipici_mcp.errors import format_api_error


def test_string_detail_passthrough():
    assert format_api_error({"detail": "Ceva nu a mers"}, 400) == "Ceva nu a mers"


def test_validation_array_dedup_and_join():
    body = {
        "detail": [
            {"msg": "field required", "loc": ["body", "x"]},
            {"msg": "field required", "loc": ["body", "y"]},
            {"msg": "value is not a valid integer"},
        ]
    }
    out = format_api_error(body, 422)
    assert out == "field required · value is not a valid integer"


def test_status_map_used_when_no_detail():
    assert "limita" in format_api_error({}, 402)
    assert "Autentificare" in format_api_error({}, 401)


def test_unknown_status_fallback():
    assert format_api_error({}, 418) == "Eroare 418"


def test_no_status_fallback():
    assert format_api_error({}, None) == "Eroare server"
