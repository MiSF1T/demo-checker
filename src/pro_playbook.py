"""Build proDemo/pro_playbook.json + .md from the pro demos in proDemo/ (tactics add-on)."""
import sys

if __name__ == "__main__":
    from paths import to_root
    to_root()
    from tactics.pro import main
    sys.exit(main())
