# Security Policy

## Scope

This repository contains a client-side, single-file workbench and its local
self-check. It has no backend of its own. When a model API is configured, the
browser sends requests directly to the chosen model vendor; the API key is
stored only in the browser's local storage and is never sent through this
project's own server.

## Reporting a vulnerability

If you find a security issue (for example, a way to exfiltrate a stored key,
an injection that crosses the assertion boundary, or a dependency issue), please
report it through a private security advisory on the repository rather than a
public issue.

Include:

- a description of the issue and its impact;
- steps or a minimal example to reproduce it;
- the file and version/tag involved;
- any suggested fix, if you have one.

Please allow a reasonable window for triage before public disclosure. Do not
test against third-party services, real customer data, or accounts you do not
own.

## What is out of scope

- Issues that depend on a malicious model vendor or a compromised browser
  extension;
- social-engineering and phishing scenarios outside the demo;
- vulnerabilities in third-party model vendors or their APIs.
