# Plagiat Quick Sort - Renommage et réorganisation
def tri_rapide(liste):
    """
    Tri rapide (Quick Sort).
    """
    if len(liste) <= 1:
        return liste
    
    element_pivot = liste[len(liste) // 2]
    gauche = [elem for elem in liste if elem < element_pivot]
    centre = [elem for elem in liste if elem == element_pivot]
    droite = [elem for elem in liste if elem > element_pivot]
    
    return tri_rapide(gauche) + centre + tri_rapide(droite)

if __name__ == "__main__":
    donnees = [64, 34, 25, 12, 22, 11, 90]
    resultat = tri_rapide(donnees)
    print(f"Trié: {resultat}")
