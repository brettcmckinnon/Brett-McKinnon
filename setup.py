from setuptools import setup, find_packages

setup(
    name="bdc-scraper",
    version="0.1.0",
    description="BDC earnings scraper – Schedule of Investments QoQ tracker",
    packages=find_packages(),
    python_requires=">=3.10",
    install_requires=[
        "requests>=2.31.0",
        "beautifulsoup4>=4.12.0",
        "lxml>=4.9.0",
        "pandas>=2.0.0",
        "rich>=13.0.0",
        "click>=8.1.0",
    ],
    entry_points={
        "console_scripts": [
            "bdc=bdc_scraper.cli:main",
        ],
    },
)
