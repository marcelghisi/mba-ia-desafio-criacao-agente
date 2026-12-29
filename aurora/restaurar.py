"""Restaura reservas e visitantes: python -m aurora.restaurar"""

from aurora import banco

if __name__ == "__main__":
    banco.restaurar()
    print("Dados do condomínio restaurados. As conversas foram mantidas.")
