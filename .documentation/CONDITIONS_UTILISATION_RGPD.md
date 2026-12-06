# CONDITIONS GÉNÉRALES D'UTILISATION, LICENCE, POLITIQUE DE CONFIDENTIALITÉ (RGPD) ET MENTIONS LÉGALES — AIZGERE

**Version du document :** v2.2.0 — Décembre 2026  
**Éditeur / Auteur :** Pinou007 (logiciel conçu et développé avec l'assistance de l'Intelligence Artificielle)  
**Adresse de contact officielle :** `contact@pinou007.fr`  
**Page officielle du projet :** `http://l.pinou007.fr/Aizgere`  
**Dépôt source :** `https://github.com/Pinou007/Aizgere`  

---

## PRÉAMBULE ET CADRE JURIDIQUE APPLICABLE

Les présentes Conditions Générales d'Utilisation, stipulations de Licence Open Source non commerciale et Politique de Confidentialité (ci-après les « **CGU** ») régissent l'installation, l'accès et l'utilisation du logiciel bureautique **Aizgere** (ci-après le « **Logiciel** ») édité à titre gratuit et non lucratif par **Pinou007** (ci-après l'« **Éditeur** »).

Le présent contrat est régi par le droit français et le droit de l'Union européenne, et notamment par :
- Le **Code civil** français (articles 1103, 1104 et 1240 et suivants relatifs à la force obligatoire des contrats et à la responsabilité civile extracontractuelle) ;
- Le **Règlement (UE) 2016/679** du Parlement européen et du Conseil du 27 avril 2016 relatif à la protection des personnes physiques à l'égard du traitement des données à caractère personnel (**RGPD**) ;
- La **Loi n° 78-17 du 6 janvier 1978** modifiée relative à l'informatique, aux fichiers et aux libertés ;
- Le **Code de la propriété intellectuelle** français (articles L. 111-1, L. 112-2, L. 122-4, L. 122-6, L. 335-2 et L. 335-3) et la **Directive 2009/24/CE** concernant la protection juridique des programmes d'ordinateur ;
- La **Loi n° 2004-575 du 21 juin 2004** pour la confiance dans l'économie numérique (**LCEN**) ;
- Les articles **323-1 à 323-8 du Code pénal** relatifs aux atteintes aux systèmes de traitement automatisé de données ;
- Le **Code de la consommation** français pour les dispositions d'ordre public applicables aux utilisateurs non professionnels.

Toute installation, exécution ou utilisation du Logiciel vaut acceptation pleine, entière et sans réserve des présentes CGU. À défaut d'acceptation, l'utilisateur doit s'abstenir d'installer ou d'utiliser le Logiciel et procéder à sa désinstallation immédiate.

---

## ARTICLE 1 — NATURE TECHNIQUE DU LOGICIEL ET ABSENCE DE SERVICE HÉBERGÉ

1.1. **Client local exclusivement** : Aizgere est une application logicielle exécutée localement sur le poste de travail de l'utilisateur (Windows ou Linux). Le Logiciel fournit une interface graphique, une capture audio locale (microphone), une restitution vocale (haut-parleurs) et un pont technique vers des outils en ligne de commande (CLI) ou moteurs tiers configurés par l'utilisateur.

1.2. **Absence d'infrastructure cloud propre** : L'Éditeur n'exploite aucun serveur d'inférence d'intelligence artificielle, aucun serveur de stockage des conversations, ni aucune API payante propre. Toutes les données de session, préférences et journaux demeurent exclusivement sur l'équipement local de l'utilisateur dans le répertoire portable `AizgereData/`.

1.3. **Indépendance financière** : L'Éditeur ne perçoit aucune commission, rétrocommission, rémunération d'affiliation ni avantage pécuniaire quelconque de la part de Google (Antigravity), Anthropic (Claude), Microsoft, ou de tout autre fournisseur tiers.

---

## ARTICLE 2 — PROPRIÉTÉ INTELLECTUELLE, LICENCE OPEN SOURCE ET INTERDICTION COMMERCIALE

2.1. **Titularité des droits** : Conformément aux articles L. 111-1 et L. 112-2 13° du Code de la propriété intellectuelle, le Logiciel, son architecture, son code source, son identité visuelle, ses traductions et sa documentation constituent une œuvre de l'esprit protégée, dont l'Éditeur (`Pinou007`) est titulaire des droits moraux et patrimoniaux.

2.2. **Droits concédés à titre gratuit** : Sous réserve du strict respect des présentes CGU, l'Éditeur concède à l'utilisateur un droit personnel, mondial, non exclusif, révocable et **strictement gratuit** de télécharger, installer, exécuter, étudier et modifier le code source du Logiciel à des fins **personnelles, éducatives, associatives ou de recherche purement non lucratives**.

2.3. **Obligation d'attribution** : Conformément au droit moral de paternité prévu à l'article L. 121-1 du Code de la propriété intellectuelle, toute redistribution, adaptation ou réutilisation gratuite d'une partie significative du Logiciel doit impérativement conserver et afficher de manière visible et loyale la mention de l'auteur original (`Pinou007`) et du nom du projet (`Aizgere`).

2.4. **Interdiction formelle d'exploitation commerciale** : Est strictement interdite sans autorisation écrite et préalable de l'Éditeur toute utilisation directe ou indirecte à titre onéreux ou commercial, incluant notamment la vente, la location, la sous-licence, l'intégration dans un produit ou service commercial, l'hébergement SaaS payant ou la monétisation publicitaire. Toute violation expose son auteur aux sanctions civiles et pénales de la contrefaçon prévues aux articles L. 335-2 et L. 335-3 du Code de la propriété intellectuelle.

2.5. **Demandes de licence commerciale** : Toute sollicitation professionnelle ou commerciale doit être adressée par écrit à `contact@pinou007.fr`.

---

## ARTICLE 3 — PROTECTION DES DONNÉES PERSONNELLES (RGPD & LOI INFORMATIQUE ET LIBERTÉS)

3.1. **Principe de minimisation et absence de collecte par l'Éditeur (Art. 5 RGPD)** : L'Éditeur ne collecte, ne reçoit, ne stocke, ne vend et ne traite aucune donnée personnelle, métrique de télémétrie, identifiant publicitaire, adresse IP ou historique conversationnel depuis le Logiciel. Aucune base de données distante n'est tenue par l'Éditeur.

3.2. **Stockage 100 % local sous contrôle exclusif de l'utilisateur** : Les fichiers générés par le Logiciel (`config.toml`, conversations JSON, dossiers `workspace/Session_*`, journaux `actions.log`, profils et copies CLI) sont enregistrés uniquement dans le dossier local `AizgereData/`. L'utilisateur conserve la maîtrise absolue et exclusive de ces fichiers (Article 4.7 RGPD).

3.3. **Flux audio et transferts vers des tiers choisis par l'utilisateur** :
- Le traitement du flux microphone s'effectue en mémoire vive locale (filtrage passe-haut, détection d'activité vocale VAD). Aucun fichier audio n'est conservé par défaut après transcription.
- Lorsque l'utilisateur sélectionne un moteur distant (Google Speech Recognition, Microsoft Edge Neural TTS, Google TTS, Google Antigravity CLI, Anthropic Claude CLI), les extraits audio ou textuels strictement nécessaires à la requête sont transmis directement depuis le poste de l'utilisateur vers les serveurs de ce fournisseur tiers, lequel agit en qualité de responsable de traitement autonome au sens du RGPD.
- Des modes 100 % hors ligne locaux (Whisper / Windows Speech / SAPI5) sont disponibles dans les Paramètres pour l'utilisateur souhaitant éviter tout transfert réseau lors de la capture ou de la synthèse vocale.

3.4. **Exercice des droits RGPD (Art. 15 à 20 RGPD)** : L'ensemble des données locales résidant sur le poste de l'utilisateur, celui-ci exerce directement et immédiatement ses droits d'accès, de rectification, de portabilité et d'effacement (« droit à l'oubli », Art. 17 RGPD) depuis l'onglet *Paramètres → Log* ou via l'assistant de désinstallation/réparation en supprimant `AizgereData/`. Pour toute question relative à la confidentialité : `contact@pinou007.fr`.

---

## ARTICLE 4 — SERVICES TIERS, QUOTAS ET CONFORMITÉ

4.1. **Soumission aux CGU tierces** : L'utilisation de Google Antigravity (`agy`), Anthropic Claude (`claude`) ou de tout autre fournisseur tiers demeure entièrement régie par les conditions générales d'utilisation, politiques d'usage acceptable et limitations de quota propres à chaque éditeur tiers.

4.2. **Absence de garantie sur l'accès tiers** : L'Éditeur ne saurait être tenu responsable d'une modification d'API, d'une coupure de service, d'un épuisement de quota, d'une suspension ou d'une résiliation de compte décidée par un fournisseur tiers.

---

## ARTICLE 5 — RISQUES LIÉS À L'AUTOMATISATION IA ET LIMITATION CRITIQUE DE RESPONSABILITÉ

5.1. **Exécution de commandes système** : Le Logiciel permet à l'assistant d'intelligence artificielle configuré par l'utilisateur d'exécuter des commandes système (PowerShell, Bash), de lancer des logiciels, de manipuler des fichiers et d'interagir avec l'environnement du système d'exploitation.

5.2. **Avertissement sur l'imprévisibilité des modèles d'IA** : Les grands modèles de langage (LLM) peuvent produire des erreurs factuelles (« hallucinations »), interpréter de façon erronée une consigne vocale ambiante ou ambigüe, ou générer des commandes susceptibles d'altérer des fichiers, de modifier la configuration système ou d'entraîner une perte de données.

5.3. **Exclusion de responsabilité (Art. 1240 et s. du Code civil)** : L'Éditeur n'ayant aucun accès technique au poste de l'utilisateur ni aucun contrôle sur les réponses ou commandes générées par les modèles tiers, **l'utilisateur demeure seul responsable** des instructions données, du niveau d'autorisation accordé dans les Paramètres et des conséquences directes ou indirectes (perte de données, altération logicielle, fuite de secrets locaux, indisponibilité) résultant de l'exécution de commandes sur sa machine.

5.4. **Mesures de prudence obligatoires** : L'utilisateur s'engage à ne jamais exposer d'informations hautement confidentielles (mots de passe maîtres, clés privées cryptographiques, données bancaires, pièces d'identité), à maintenir des sauvegardes régulières et à activer la demande de confirmation préalable dans *Paramètres → Général / Espace de travail* lorsqu'il souhaite valider manuellement les opérations sensibles.

5.5. **Usage licite (Art. 323-1 Code pénal)** : L'utilisateur s'interdit d'utiliser le Logiciel et ses capacités d'automatisation pour accéder frauduleusement à des systèmes tiers, contourner des mesures techniques de protection ou porter atteinte aux droits d'autrui.

---

## ARTICLE 6 — FOURNITURE « EN L'ÉTAT », ALÉAS TECHNIQUES ET SIGNALEMENT DE BUGS

6.1. **Absence de garantie commerciale** : Dans toute la mesure permise par la loi applicable, le Logiciel est fourni **« en l'état » (« AS IS »)** et selon disponibilité, sans garantie de disponibilité continue, d'absence de défauts, d'adéquation à un usage particulier ou de compatibilité universelle avec l'ensemble des périphériques audio et pilotes du marché.

6.2. **Comportements anormaux** : Malgré le soin apporté au développement, le Logiciel peut présenter des anomalies, fuites de mémoire, boucles ou fermetures inopinées (« crashs »). L'utilisateur est invité à signaler tout dysfonctionnement via le bouton *Signaler un bug* dans *Paramètres → Log*, sur GitHub (`https://github.com/Pinou007/Aizgere/issues`) ou par courriel à `contact@pinou007.fr`.

---

## ARTICLE 7 — MISES À JOUR, RÉPARATION ET DÉSINSTALLATION

7.1. **Mises à jour** : Le Logiciel peut vérifier la disponibilité de nouvelles versions publiées sur GitHub. L'installation d'une mise à jour demeure à l'initiative et sous le contrôle de l'utilisateur.

7.2. **Maintenance et Désinstallation** : L'assistant de maintenance permet à tout moment de réparer l'installation, de réinstaller les CLI tiers, de supprimer sélectivement les données locales `AizgereData/` ou de désinstaller complètement le Logiciel.

---

## ARTICLE 8 — DROIT APPLICABLE ET JURIDICTION COMPÉTENTE

Les présentes CGU sont soumises au droit français. En cas de différend relatif à leur interprétation ou leur exécution, les parties s'efforceront de rechercher une solution amiable préalable via `contact@pinou007.fr`. À défaut d'accord amiable, et sous réserve des dispositions impératives protectrices applicables aux consommateurs au sein de l'Union européenne, tout litige relèvera des juridictions françaises compétentes.

---

## ARTICLE 9 — SÉCURITÉ, ISOLATION PORTABLE ET AUDITABILITÉ

9.1. **Transparence du code source** : L'intégralité du code source d'Aizgere est publiée à des fins d'inspection et de vérification. Aucun module caché de télémétrie, de minage ou de prise de contrôle à distance n'est présent dans le Logiciel.

9.2. **Journalisation locale** : Toutes les actions exécutées (clics, appels CLI, erreurs) peuvent être consultées en toute transparence dans `AizgereData/logs/last_logs.log` et les fichiers datés `YYYY-MM-DD.log`. L'utilisateur peut désactiver ou purger ces journaux à tout moment.

9.3. **Recommandations de sécurité** : L'utilisateur doit veiller à maintenir son système d'exploitation à jour, à protéger l'accès physique et logique de sa session Windows/Linux/macOS, et à ne jamais accorder les droits administrateur au Logiciel s'il n'en a pas l'utilité explicite.

---

## ARTICLE 10 — DURÉE, RÉSILIATION ET EFFETS DE LA DÉSINSTALLATION

Les présentes CGU s'appliquent pendant toute la durée d'utilisation du Logiciel. L'utilisateur peut y mettre fin à tout moment en désinstallant le Logiciel via l'assistant intégré (`Aizgere-Uninstall.exe`) et en choisissant de supprimer le répertoire `AizgereData/`, ce qui entraîne l'effacement définitif de l'ensemble de ses préférences, journaux et historiques locaux.

