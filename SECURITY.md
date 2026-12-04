# Security notes

- Never commit API keys, GitHub tokens, Bale session files, database files or logs.
- The app stores cloud API keys and GitHub tokens using the OS keyring. On Windows this is intended to use Windows Credential Manager.
- The SQLite database is local under %LOCALAPPDATA%\PersonalAgent.
- Bale's balelink library is unofficial and operates a normal user account through Bale's internal protocol. The account may be restricted. Its published documentation says channel reading is not supported. Use only if you accept those risks.
- The Bale adapter in this repository is read-only and calls only iter_history.
- GitHub requests are GET-only. Telegram and YouTube integrations read public content.
- File organization is a user-selected operation with a preview and confirmation. The current implementation does not delete files.
