# Linx DMS Apollo Update Manager

![Linx DMS Apollo Update Manager](design/ApolloUpdateManager-github.png)

[Português](README.md) · [Releases](https://github.com/vegosolutions/ApolloUpdateManager/releases)

A Windows application that downloads and prepares Linx DMS Desktop updates from a central URL. It includes a GUI, scheduling, logs, local auditing, and signed self-updates.

## Installation and use

Download the installer from Releases when a version is available. Configure a dedicated update directory and the HTTPS URL of the central JSON. Enable the scheduled task under Automation for the current user.

**Warning:** publishing replaces the entire destination directory. Use a dedicated directory, make a backup, and validate on a test machine first. Scheduled tasks require a logged-in user and write access to the destination.

The central JSON can contain the following fields. Replace the example addresses with your own.

```json
{
  "versao": "5.19",
  "url": "https://example.com/dms.zip",
  "ativo": true
}
```

The last valid URL is cached locally for offline use. The optional `aum` object contains the version, URL, SHA-256, and Ed25519 signature for self-updates. Keep the private signing key outside the repository.

## Development

Windows and Python 3.11+ with Tkinter are required. Install Inno Setup 6 to build the installer.

```powershell
py -m venv .venv-build
& .\.venv-build\Scripts\python.exe -m pip install -r requirements.txt -r empacotamento\requirements-build.txt
& .\.venv-build\Scripts\python.exe -m unittest discover -s tests
& .\.venv-build\Scripts\python.exe -m apollo_manager --gui
```

The scripts in [comandos](comandos/README.md) build the application, installer and ZIP, and sign release metadata. Configure your own signing key before building a release. The public key is stored in `apollo_manager/release_key.py`.

## Structure and limitations

Application code is in `apollo_manager/`, tests in `tests/`, packaging in `empacotamento/` and `comandos/`, and technical specifications in `docs/`.

The central JSON uses HTTPS or a UNC path. ZIP downloads support HTTP and HTTPS, with HTTPS recommended. Self-updates require write access to the installation directory. Abrupt interruptions may require manual recovery as described in [comandos/README.md](comandos/README.md).

This project is independent of the DMS vendor. Third-party trademarks and packages remain the property of their respective owners and are not distributed under this license.

## License

[MIT](LICENSE)
