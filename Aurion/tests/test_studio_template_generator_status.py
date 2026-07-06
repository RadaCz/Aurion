import pytest

pytestmark = [pytest.mark.studio]

def test_all_catalog_templates_have_generators():
    from studio.catalog import template_ids
    from studio.generators import generator_status

    missing = [tid for tid in template_ids() if generator_status(tid) != "OK"]
    assert missing == []

def test_unknown_template_is_hard_error(tmp_path):
    from studio.generators import ensure_project_generated

    with pytest.raises(ValueError):
        ensure_project_generated(tmp_path / "p", template_id="does_not_exist", options={})
