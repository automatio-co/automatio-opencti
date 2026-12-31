# Automatio for OpenCTI

An internal enrichment connector for [OpenCTI](https://github.com/OpenCTI-Platform/opencti). It shows the web page behind a URL, a domain name or a hostname without opening it: [Automatio](https://automatio.ai) opens the page, and the connector adds its title, its text and a screenshot to the observable.

The connector is in [`connector`](connector); what it does, what it sends and how to run it is in [its README](connector/README.md).

Each push runs, in GitHub Actions:

- the formatters, linters and dependency check of [OpenCTI-Platform/connectors](https://github.com/OpenCTI-Platform/connectors), from its `master` branch, and the unit tests;
- the built image in a real OpenCTI platform ([`e2e`](e2e)). The Automatio API is replaced there by a small stand-in that answers in the same format, because no API key is stored on GitHub.

MIT licence.
