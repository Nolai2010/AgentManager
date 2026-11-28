if __package__:
    from .cli import main
else:
    from agentmanager.cli import main

raise SystemExit(main())
