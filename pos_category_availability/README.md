# POS – Disponibilité des catégories (`pos_category_availability`)

Un seul écran pour activer ou désactiver les catégories de produits POS dans
chaque point de vente : lignes = catégories, colonnes = points de vente.

## Versions

| Archive | Odoo | Testé |
|---|---|---|
| `pos_category_availability_odoo18-19.zip` | 18.0 et 19.0 (même code) | 12 tests OK + écran vérifié |
| `pos_category_availability_odoo17.zip` | 17.0 (`<tree>` au lieu de `<list>`) | 12 tests OK + écran vérifié |

Hébergement : Odoo.sh ou serveur on-premise. Odoo Online (*.odoo.com) n'accepte
pas les modules Python personnalisés.

## Installation

1. Décompresser l'archive dans un dossier de votre `addons_path`
   (Odoo.sh : le pousser dans le dépôt Git de la branche).
2. Redémarrer Odoo, activer le mode développeur.
3. Applications › Mettre à jour la liste des applications.
4. Rechercher « Disponibilité des catégories » › Installer.

Dépendance unique : `point_of_sale`.

## Utilisation

**Point de Vente › Produits › Disponibilité des catégories**

- Cliquer une case = rendre la catégorie disponible ou non dans ce point de
  vente. L'enregistrement est immédiat.
- Colonne **Tous** : coche ou décoche la catégorie dans tous les points de vente.
- En-tête de colonne :
  - ☑ coche toutes les catégories pour ce point de vente ;
  - ↺ supprime la restriction (le point de vente affiche tout).
- Champ de recherche : filtre les lignes par nom.

Variante : **Point de Vente › Produits › Disponibilité des catégories (liste)**,
vue liste éditable (étiquettes par point de vente, modification en masse en
sélectionnant plusieurs lignes). Le champ apparaît aussi en cases à cocher
sur la fiche de chaque catégorie POS.

### Règles

| Action | Effet automatique |
|---|---|
| Cocher une catégorie | Ses parents **et** ses sous-catégories sont cochés |
| Décocher une catégorie | Ses sous-catégories sont décochées |
| Décocher la dernière catégorie d'un POS | Refusé (message d'erreur) |
| Premier décochage sur un POS « Tout est affiché » | Toutes les autres catégories restent cochées, puis la restriction s'active |
| Nouvelle catégorie créée | Visible dans les POS non restreints ; à cocher dans les POS restreints |

Ensuite, on peut recocher un enfant isolément (ex. : Boissons › Bières sans
Boissons › Softs).

### Session de caisse ouverte

Le POS charge catégories et produits à l'ouverture. Un changement fait
pendant une session ouverte est enregistré, mais il apparaît en caisse
seulement après rechargement de la page POS (F5). La matrice signale ces
points de vente avec le badge « Session ouverte ».

## Droits d'accès

| Groupe | Accès |
|---|---|
| Point de Vente / Administrateur | Tout (reçoit automatiquement le groupe ci-dessous) |
| **POS : gérer la disponibilité des catégories** | Menu + matrice + liste ; aucun autre réglage POS (paiements, tarifs…) |
| Point de Vente / Utilisateur seul | Pas d'accès |

Attribuer le groupe dédié (toutes versions) : mode développeur ›
Paramètres › Utilisateurs et sociétés › Groupes › « POS : gérer la
disponibilité des catégories » › onglet Utilisateurs › ajouter les personnes.

## Fonctionnement technique

Le module ne crée aucune table. Il pilote les deux champs natifs de
`pos.config` que le POS utilise déjà pour filtrer ce qu'il charge :
`limit_categories` (« Restreindre les catégories ») et
`iface_available_categ_ids`.

| Fichier | Rôle |
|---|---|
| `models/pos_config.py` | `_set_categories_availability()` : point d'entrée unique (règles parents/enfants, garde-fous) ; API JSON de la matrice ; surcharge Odoo 18 |
| `models/pos_category.py` | Champ `available_in_pos_ids` calculé (état réel), avec inverse et recherche |
| `static/src/matrix/*` | Action client OWL (matrice) |
| `views/*.xml` | Vue liste éditable, recherche, champ sur la fiche, menus |
| `security/*` | Groupe dédié + droits |
| `tests/test_availability.py` | 12 tests |

Filtrage côté POS (code natif Odoo, non modifié) :

- **Odoo 17** : `pos.session._loader_params_pos_category` et
  `pos.config._get_available_product_domain`.
- **Odoo 18** : `pos.category._load_pos_data_domain` et
  `pos.config._get_available_product_domain`, via
  `pos.config._get_available_categories`. Odoo 18 y ajoute d'office tous les
  descendants des catégories cochées ; le module surcharge cette méthode pour
  utiliser la liste exacte, sinon décocher une sous-catégorie serait sans effet.
- **Odoo 19** : `pos.category._load_pos_data_domain` et
  `product.template._load_pos_data_domain`.

Un produit est chargé si au moins une de ses catégories POS (`pos_categ_ids`)
est cochée. Un produit sans catégorie POS n'apparaît pas dans un point de
vente restreint.

Odoo 17/18 interdisent de modifier ces champs pendant une session ouverte ;
le module utilise le contexte prévu par Odoo
(`bypass_categories_forbidden_change`).

## Tests

```bash
odoo-bin -d <base> -u pos_category_availability \
  --test-enable --test-tags=/pos_category_availability --stop-after-init
```
