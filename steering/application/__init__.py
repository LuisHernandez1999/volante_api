"""Camada de aplicação — Use Cases (regras de negócio da aplicação).

Orquestra o ``domain`` (regras puras) com a ``infrastructure`` (persistência).
É onde os casos de uso vivem, separados por intenção:

- ``services``  → comandos (escrita); única camada que muda estado.
- ``selectors`` → consultas (leitura).

Não conhece HTTP nem ``request`` — isso é responsabilidade de ``interfaces``.
"""
