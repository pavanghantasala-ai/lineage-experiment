import argparse

from . import experiment


def main():
    p = argparse.ArgumentParser(prog="python -m lab.cli")
    p.add_argument("act", choices=["drift", "lineage", "heldout", "all"])
    a = p.parse_args()
    if a.act in ("drift", "all"):
        experiment.act1_drift()
    if a.act in ("lineage", "all"):
        experiment.act2_lineage()
    if a.act in ("heldout", "all"):
        experiment.act3_heldout()


if __name__ == "__main__":
    main()
