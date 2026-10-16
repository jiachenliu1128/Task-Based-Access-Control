# Python runs this module for: python -m pipeline
# Reuse the same CLI as the installed wbac command.
from .cli import main

# Pass the CLI return value back to the shell as the process exit status.
raise SystemExit(main())
