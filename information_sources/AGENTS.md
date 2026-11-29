# Information sources

Desktop settings use registry.py and connection.py to manage local configuration and source trust. Roles call operations.py. Keep provider credentials inside this module and preserve the existing user settings location. Each provider in sources/ owns its configuration schema and retrieval entry point.
