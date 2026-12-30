# 5. One container for the API and the console

Status: accepted, December 2026

## Context

The console is a set of static files. A second web server would add an image, a port and a proxy for WebSockets.

## Decision

The API serves the built console from the same origin. During development the Vite server runs on its own port and forwards the API calls.

## Consequences

One port, one health check, and the replay socket can require the same origin. Training needs PyTorch, so it has its own, larger image. The image that serves does not contain it.
