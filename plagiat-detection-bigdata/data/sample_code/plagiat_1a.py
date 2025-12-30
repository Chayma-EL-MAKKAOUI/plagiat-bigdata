# Plagiat 1: Renommage des variables (Type A - Très similaire)
def recherche_binaire(tableau, cible):
    """
    Effectue une recherche binaire sur un tableau trié.
    Retourne l'index de la cible si trouvée, sinon -1.
    """
    gauche = 0
    droite = len(tableau) - 1
    
    while gauche <= droite:
        milieu = (gauche + droite) // 2
        
        if tableau[milieu] == cible:
            return milieu
        elif tableau[milieu] < cible:
            gauche = milieu + 1
        else:
            droite = milieu - 1
    
    return -1

def principale():
    nombres = [1, 3, 5, 7, 9, 11, 13, 15, 17, 19]
    resultat = recherche_binaire(nombres, 7)
    print(f"Trouvé à l'index: {resultat}")

if __name__ == "__main__":
    principale()
