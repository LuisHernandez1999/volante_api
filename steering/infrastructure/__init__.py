"""Camada de infraestrutura — Frameworks & Drivers.

O anel mais externo da Clean Architecture: detalhes técnicos substituíveis.
Aqui mora a persistência (Django ORM) e o Django admin. Depende do ``domain``
(para os valores/regras), mas o ``domain`` nunca depende daqui.
"""
