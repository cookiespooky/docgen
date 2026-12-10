from pathlib import Path

from setuptools import find_packages, setup

README = Path(__file__).with_name("README.md")

setup(
    name="docgen",
    version="0.1.0",
    description="Documents from Markdown templates: filled from ready fields, or gathered from notes by a settings file",
    long_description=README.read_text(encoding="utf-8") if README.is_file() else "",
    long_description_content_type="text/markdown",
    author="Anton Lozhkin",
    license="MIT",
    url="https://github.com/cookiespooky/docgen",
    classifiers=[
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.10",
    packages=find_packages(include=["docgen", "docgen.*"]),
    package_data={"docgen": ["dictionaries/*.json"]},
    install_requires=["PyYAML"],
    entry_points={"console_scripts": ["docgen=docgen.__main__:main"]},
)
