# Social Publisher

Application locale pour publier sur **TikTok, pages Facebook, Instagram, YouTube et LinkedIn** depuis une seule interface, uniquement via les API officielles (pas de scraping, pas d'automatisation de navigateur, pas de connexion par mot de passe).

## Fonctions

- Plusieurs **projets** : chacun a ses propres pages, ou réutilise une page déjà connectée.
- Publication sur **tous les réseaux d'un projet en une fois**, immédiate ou **programmée**.
- Statut indépendant par destination : `PENDING`, `VALIDATING`, `UPLOADING`, `PROCESSING`, `PUBLISHED`, `FAILED`, `RETRY_PENDING`, `CANCELLED`.
- Reprise après redémarrage, réessais avec délai uniquement pour les erreurs temporaires, clé d'idempotence, aucun doublon si le résultat d'une publication est incertain.
- Médiathèque (images et vidéos), historique, tableau de bord, réglages par plateforme.
- OAuth avec contrôle du `state`, PKCE quand c'est possible, jetons chiffrés en base, aucun secret dans les réponses ni les logs.

## Architecture

| Dossier | Contenu |
|---|---|
| `backend/` | Flask 3, SQLAlchemy, Flask-Migrate, worker APScheduler |
| `frontend/` | Next.js (App Router), TypeScript, Tailwind, TanStack Query |
| `database/create_mysql.sql` | Création de la base et de l'utilisateur MySQL |
| `storage/` | Médias locaux (ignorés par git) |

## Prérequis

- Python 3.12+
- Node.js 20+
- MySQL 8+ (attention : MariaDB n'est pas prévu)

## Installation (Windows)

1. **Base de données.** Dans `database/create_mysql.sql`, remplacez `CHANGE_ME` par un mot de passe, puis exécutez le script avec un compte administrateur MySQL.
2. **Configuration.** Copiez `.env.example` en `.env` à la racine et remplissez-le (voir plus bas). Ne publiez jamais ce fichier.
3. **Serveur :**
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m flask --app run db upgrade
   .\.venv\Scripts\python.exe run.py
   ```
4. **Site**, dans un second terminal :
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
   Créez `frontend/.env.local` avec `NEXT_PUBLIC_API_URL=http://127.0.0.1:5000/api/v1` (le `.env` racine n'est pas lu par Next.js).
5. Ouvrez `http://127.0.0.1:3000`, créez un compte, puis connectez vos réseaux.

Si le port 5000 est occupé, ajoutez `PORT=5055` dans `.env` et utilisez 5055 partout (adresses de retour OAuth, `BACKEND_URL`, `NEXT_PUBLIC_API_URL`).

Les publications programmées ne partent que si le serveur (`run.py`) tourne à l'heure prévue.

## Variables d'environnement

Voir `.env.example`, qui liste toutes les variables. Les clés se génèrent ainsi :

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"   # TOKEN_ENCRYPTION_KEY
python -c "import secrets; print(secrets.token_urlsafe(48))"                                # SECRET_KEY, JWT_SECRET_KEY, MEDIA_URL_SIGNING_KEY
```

## Connecter les réseaux

Pour chaque réseau, créez une application développeur chez la plateforme, copiez ses identifiants dans `.env` et déclarez l'adresse de retour `http://127.0.0.1:5000/api/v1/oauth/<reseau>/callback` (`youtube`, `linkedin`, `facebook`, `instagram`, `tiktok`). Utilisez toujours `127.0.0.1`, pas `localhost`.

| Réseau | Portail | Variables | Remarques |
|---|---|---|---|
| YouTube | Google Cloud Console, API YouTube Data v3 | `GOOGLE_*` | Ajoutez-vous comme utilisateur test. Application non vérifiée : vidéos privées, reconnexion fréquente. |
| LinkedIn | linkedin.com/developers | `LINKEDIN_*` | Produits « Sign In with LinkedIn using OpenID Connect » et « Share on LinkedIn ». Pages entreprise : autorisation LinkedIn requise, puis `LINKEDIN_ORGANIZATION_ACCESS=true`. Jeton valable 60 jours. |
| Facebook | developers.facebook.com | `META_APP_ID`, `META_APP_SECRET`, `META_GRAPH_API_VERSION`, `FACEBOOK_OAUTH_REDIRECT_URI` | Autorisations : `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `pages_manage_engagement`, `pages_read_user_engagement`, `publish_video`. |
| Instagram | Même application Meta | `META_INSTAGRAM_CONFIG_ID`, `INSTAGRAM_OAUTH_REDIRECT_URI` | Compte professionnel lié à une page Facebook ; configuration Facebook Login for Business. |
| TikTok | developers.tiktok.com | `TIKTOK_*` | Login Kit + Content Posting API. Sans audit TikTok, publications privées. |

**HTTPS.** Selon la documentation officielle, TikTok exige une adresse de retour en HTTPS pour une application web ; Facebook, Instagram et LinkedIn demandent HTTPS ou ne mentionnent pas le local. Google accepte une adresse locale. Pour TikTok, il faudra donc une adresse HTTPS publique (le site et le serveur doivent partager la même adresse, ce qui n'est pas encore géré).

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest          # SQLite en mémoire
$env:TEST_DATABASE_URL = "mysql+pymysql://user:pass@127.0.0.1:3306/sp_tests?charset=utf8mb4"
.\.venv\Scripts\python.exe -m pytest          # MySQL (la base de test est vidée)

cd ..\frontend
npx tsc --noEmit; npx eslint .; npm test
```

Les tests n'utilisent jamais de vrai compte : les réponses des plateformes sont simulées.

## Migrations

```powershell
cd backend
.\.venv\Scripts\python.exe -m flask --app run db upgrade     # appliquer
.\.venv\Scripts\python.exe -m flask --app run db migrate -m "description"
.\.venv\Scripts\python.exe -m flask --app run db check
```

## État et limites

- Les connecteurs n'ont été testés qu'avec des réponses simulées, pas avec de vrais comptes. Testez chaque réseau avec un compte de test avant de publier pour de vrai.
- Facebook demande des autorisations supplémentaires aux trois de base ; leur nécessité n'est pas vérifiée.
- Le jeton d'une page Facebook et ceux de LinkedIn (60 jours) demandent une reconnexion à l'expiration.
- Pas encore fournis : Docker Compose, scripts d'installation, documentation détaillée de l'API.
- Rien n'est publié réellement sans votre confirmation dans l'interface.
