from acb import config


def test_paths_exist():
    assert config.DATA.is_dir()
    assert config.FIGURES.is_dir()
