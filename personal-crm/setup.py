from setuptools import setup, find_packages
from pathlib import Path

long_description = (Path(__file__).parent / "README.md").read_text(encoding="utf-8")

setup(
    name="personal-crm",
    version="0.1.0",
    description="AI-powered personal CRM built on Gmail, Google Calendar, and Box",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="Personal CRM",
    python_requires=">=3.11",
    packages=find_packages(exclude=["tests*"]),
    install_requires=[
        "google-auth>=2.22.0",
        "google-auth-oauthlib>=1.1.0",
        "google-auth-httplib2>=0.1.1",
        "google-api-python-client>=2.108.0",
        "sentence-transformers>=2.7.0",
        "numpy>=1.24.0",
        "click>=8.1.7",
        "rich>=13.7.0",
        "rapidfuzz>=3.5.2",
        "beautifulsoup4>=4.12.3",
        "lxml>=4.9.4",
        "python-dateutil>=2.8.2",
        "python-dotenv>=1.0.0",
    ],
    extras_require={
        "box": ["boxsdk>=3.9.2"],
    },
    entry_points={
        "console_scripts": [
            "crm=crm.main:cli",
        ],
    },
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
)
