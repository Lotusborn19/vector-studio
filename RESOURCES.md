# Vector open-source resources

Every major open-source project for the Anki/DDL Vector robot found on GitHub (Nov 2026), sorted by what it does. The same list is in the app's **Resources** tab.

These projects are linked, not copied in. Each one keeps its own license and authors, so check its license before reusing code. "check" means I couldn't confirm the license.


## Servers (replace the cloud)

| Project | Language | License | Status | What it's for |
| --- | --- | --- | --- | --- |
| [wire-pod](https://github.com/kercre123/wire-pod) | Go | MIT | active | Free server that brings Vector's voice back. Vector Studio is built to sit next to it. |
| [WirePod installers](https://github.com/kercre123/WirePod/releases/latest) | - | MIT | active | Ready-made .deb, Windows, macOS and Android builds of wire-pod. |
| [wire-prod-pod (old)](https://github.com/kercre123/wire-prod-pod) | Go | - | archived | Archived predecessor. Use wire-pod instead. |
| [chipper (DDL)](https://github.com/digital-dream-labs/chipper) | Go | check repo | reference | Digital Dream Labs' open-sourced voice server that wire-pod grew from. |

## SDKs (code that controls Vector)

| Project | Language | License | Status | What it's for |
| --- | --- | --- | --- | --- |
| [vector-python-sdk (cyb3rdog fork)](https://github.com/cyb3rdog/vector-python-sdk) | Python | Apache-2.0 (check) | active | Extended SDK fork; published as wirepod_vector_sdk on PyPI. Vector Studio uses this. |
| [wirepod_vector_sdk (PyPI)](https://pypi.org/project/wirepod-vector-sdk) | Python | - | active | pip install wirepod_vector_sdk |
| [wirepod_vector_sdk_audio (PyPI)](https://pypi.org/project/wirepod-vector-sdk-audio/) | Python | - | active | Same SDK plus live microphone streaming through wire-pod. Good next step for voice features. |
| [anki/vector-python-sdk (original)](https://github.com/anki/vector-python-sdk) | Python | Apache-2.0 (check) | reference | Anki's original SDK and examples. Old but the docs still help. |
| [ikkez/vector-python-sdk](https://github.com/ikkez/vector-python-sdk/releases) | Python | - | older | Earlier unofficial SDK fork (0.7.x). |
| [fforchino/vector-go-sdk](https://github.com/fforchino/vector-go-sdk) | Go | - | active | Go SDK recommended by the wire-pod wiki for plugins. |
| [codaris/anki.vector.sdk](https://github.com/codaris/anki.vector.sdk) | C# / .NET | - | older | .NET SDK on NuGet, with extras like face enrollment. |
| [codaris/anki.vector.samples](https://github.com/codaris/anki.vector.samples) | C# | - | older | Example programs for the .NET SDK. |

## Firmware + OS (root / unlocked bots)

| Project | Language | License | Status | What it's for |
| --- | --- | --- | --- | --- |
| [os-vector/wire-os](https://github.com/os-vector/wire-os) | C | GPL-3.0 | active | WireOS custom firmware; builds a full OTA. Needs an unlocked/dev bot. |
| [kercre123/victor](https://github.com/kercre123/victor) | C++ | - | advanced | Vector robot source code tree used for custom builds. |
| [vector-animations-build (DDL)](https://github.com/digital-dream-labs/vector-animations-build) | Python | - | advanced | Build and edit Vector's animations (needs OSKR + SSH). |
| [Vector docs (os-vector)](https://os-vector.github.io/vector-docs/) | Docs | - | active | Community docs: custom firmware, OS internals, install methods. |

## Apps, features + tools

| Project | Language | License | Status | What it's for |
| --- | --- | --- | --- | --- |
| [fforchino/vectorx](https://github.com/fforchino/vectorx) | JavaScript | - | active | New voice commands and features that run on top of wire-pod. |
| [rmountjoy92/VectorCloud](https://github.com/rmountjoy92/vectorcloud) | Python (Flask) | GPL-3.0 | deprecated | Older web interface for Vector. Ideas for Vector Studio features. |
| [judahr/vector-plus](https://github.com/judahr/vector-plus) | C# | - | older | Framework for adding new behaviors that run continuously. |
| [robojay/anki_vector_tests](https://github.com/robojay/anki_vector_tests) | Python | Apache-2.0 | older | Scripts testing many SDK features. Great to paste into the Terminal. |
| [rushic24/vector-sdk-docker](https://github.com/rushic24/vector-sdk-docker) | Docker | - | older | Run the Vector SDK in a Docker container. |
| [Anki-Vector-ROS2 (OSKR notes)](https://github-wiki-see.page/m/gregory-j-r/Anki-Vector-ROS2/wiki/OSKR) | ROS2 | - | advanced | ROS 2 work plus clear OSKR unlock notes. |

## Lists + guides

| Project | Language | License | Status | What it's for |
| --- | --- | --- | --- | --- |
| [awesome-anki-vector](https://github.com/open-ai-robot/awesome-anki-vector) | List | - | older | Big older curated list of Vector projects. |
| [wire-pod wiki](https://github.com/kercre123/wire-pod/wiki) | Docs | - | active | Install, troubleshooting and developer notes. |
