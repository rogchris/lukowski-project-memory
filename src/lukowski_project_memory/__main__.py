"""Validate configuration or start an explicitly selected local transport."""

import asyncio
import logging
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from lukowski_project_memory.config import ConfigurationError, load_settings
from lukowski_project_memory.logging import Event, configure_logging
from lukowski_project_memory.modules.knowledge.module import KNOWLEDGE_SCOPES, make_knowledge_module
from lukowski_project_memory.modules.mail.module import MAIL_SCOPES, make_mail_module
from lukowski_project_memory.modules.synthetic import SYNTHETIC_MODULE
from lukowski_project_memory.security.runtime import request_actor, request_objects, request_origin
from lukowski_project_memory.transports.http import serve_http

_logger = logging.getLogger(__name__)
_MODULES = (SYNTHETIC_MODULE,)
_TOOL_SCOPES = {"synthetic_add": "synthetic.add.read", **MAIL_SCOPES, **KNOWLEDGE_SCOPES}


def main(argv: Sequence[str] | None = None) -> int:
    args = tuple(sys.argv[1:] if argv is None else argv)
    if args == ("--glama",):
        from lukowski_project_memory.transports.glama import main as serve_glama

        return serve_glama()
    if args[:1] == ("review",):
        from lukowski_project_memory.review import main as review

        return review(args[1:])
    if "--stdio" in args or "--help" in args or "-h" in args:
        from lukowski_project_memory.transports.stdio import main as serve_stdio

        return serve_stdio(args)
    try:
        if args not in ((), ("--http",)):
            raise ConfigurationError("Invalid transport option.")
        settings = load_settings(os.environ, available_modules={"synthetic", "mail", "knowledge"})
        modules = list(_MODULES)
        if "knowledge" in settings.enabled_modules:
            assert settings.knowledge_dir is not None
            modules.append(
                make_knowledge_module(Path(settings.knowledge_dir), origin=request_origin)
            )
        if "mail" in settings.enabled_modules:
            if settings.mail_file is None:
                raise ConfigurationError("Enabled mail module requires a private configuration.")
            modules.append(
                make_mail_module(
                    Path(settings.mail_file),
                    actor=request_actor,
                    permitted_objects=request_objects,
                )
            )
    except ConfigurationError:
        configure_logging()
        _logger.error(Event.CONFIGURATION_INVALID)
        return 2

    configure_logging(settings.log_level)
    if not args:
        _logger.info(Event.FOUNDATION_READY)
        return 0

    try:
        asyncio.run(serve_http(modules, settings, _TOOL_SCOPES))
    except ConfigurationError:
        _logger.error(Event.CONFIGURATION_INVALID)
        return 2
    except KeyboardInterrupt:
        return 0
    except (Exception, SystemExit):
        _logger.error(Event.TRANSPORT_FAILED)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
