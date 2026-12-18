# Security

Use LAN features only on trusted private networks. Do not expose the game transport to the Internet. Treat external map and GLB files as untrusted inputs and use up-to-date dependencies. Report security concerns via the repository owner rather than posting sensitive logs publicly. Remove addresses, local paths and credentials from reports. The repository has not undergone an independent security audit.

Version 0.17.11.2 validates bounded JSON frames, message direction and snapshot fields before state changes. These measures do not authenticate participants, encrypt traffic or eliminate all denial-of-service risks. Only run on trusted LANs.
