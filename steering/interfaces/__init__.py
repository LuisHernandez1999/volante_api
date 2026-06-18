"""Camada de interface — Interface Adapters.

Traduz o mundo externo (HTTP/JSON) para os casos de uso e vice-versa:

- ``serializers`` → validação e formato na fronteira (entrada/saída).
- ``views``       → controllers finos (DRF) + a página do dashboard.
- ``urls``        → roteamento.

Depende de ``application`` (casos de uso); não contém regra de negócio.
"""
