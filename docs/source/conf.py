"""Settings of the manual. CITATION.cff and meerkat.toml give the rest."""

extensions = ["sphinx.ext.viewcode", "autoapi.extension", "meerkat.sphinx_site"]

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "pytest": ("https://docs.pytest.org/en/stable", None),
}
autoapi_dirs = ["../../src/pytest_pep723"]

meerkat_nav_links = [
    {
        "title": "PyPI",
        "url": "https://pypi.org/project/pytest-pep723/",
        "external": True,
    },
]
