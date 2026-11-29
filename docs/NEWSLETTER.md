# Newsletter

L'etape 8 du MVP ajoute la migration `0009_newsletter` et sept tables :
`newsletter_subscribers`, `newsletter_confirmations`, `newsletter_subscriber_events`,
`newsletter_campaigns`, `newsletter_articles`, `newsletter_campaign_events`,
`newsletter_deliveries`. Les abonnements sont independants des comptes utilisateurs.
Les routes se trouvent sous `/api/v1/newsletter` et sont explorables dans `/docs`.

## Abonnement et consentement

`POST /subscribe` accepte une adresse email, une langue fr/ht/en et `consent: true`
obligatoire. Il renvoie toujours la meme reponse 202, que l'adresse soit nouvelle,
deja abonnee ou limitee. Les emails sont uniques sans distinction de casse.
Trois demandes par adresse et par heure sont possibles ; au-dela, le dernier lien
reste valable. Les routes publiques POST ont aussi une limite de 30 demandes par
adresse IP et par minute, avec HTTP 429 et `Retry-After` en cas de depassement.

Le formulaire public Next.js enregistre deja les demandes et le consentement sans
necessiter SMTP. Tant que la configuration SMTP n'est pas faite, ces demandes
restent `pending` et ne recoivent aucune campagne. La page admin peut consulter
les demandes en attente via `GET /api/v1/newsletter/subscribers?status=pending`.
L'interface `/redaction/administration/abonnements` permet aussi aux comptes
autorisés de filtrer les abonnements par état et langue, de parcourir les pages
et de consulter l'historique des consentements. Elle ne change aucun abonnement.
Un abonnement est indépendant d'un compte utilisateur ; l'interface lecteur ne
peut donc pas en déduire son état à partir de sa session. Le lien email de
désabonnement reste le moyen de se retirer sans connexion.

L'abonnement reste `pending` jusqu'a la confirmation du lien recu par email.
Le lien expire apres 24 heures par defaut et n'est utilisable qu'une fois.
Une nouvelle demande en attente remplace le lien precedent. Une demande anonyme
sur une adresse deja active ne modifie ni sa langue ni son consentement.

Apres confirmation, un email de bienvenue contient un lien de desabonnement.
Ce lien n'exige aucune connexion et n'expire pas tant que cet abonnement reste
valable. Le desabonnement est idempotent et abandonne immediatement les messages
encore en attente, y compris ceux d'une campagne deja mise en file.
Se reabonner exige une nouvelle confirmation ; les anciens liens de desabonnement
et les anciennes generations de messages ne redeviennent pas valables.
Pour changer de langue, se desabonner puis confirmer un nouvel abonnement.

Les pages GET `/confirm` et `/unsubscribe` demandent un clic explicite.
Elles ne changent jamais l'abonnement lors d'une simple ouverture ou d'un passage
de scanner email. Le jeton voyage dans le fragment `#...` du lien, puis dans le
corps JSON du POST : il n'apparait pas dans la requete GET ni les journaux d'acces.
La page retire le fragment de l'adresse affichee, interdit l'envoi de referents
et n'utilise aucun stockage local. Ces pages de confirmation sont en francais ;
les emails d'abonnement, de bienvenue et de desabonnement respectent la langue choisie.

Les jetons de confirmation sont haches. Le jeton de desabonnement est hache pour
sa verification et chiffre pour sa reutilisation dans les prochaines campagnes.
Les corps et destinataires des messages en file sont chiffres avec la cle
`AUTH_ENCRYPTION_KEY` existante. Conserver cette cle avec les sauvegardes sans
la remplacer sur une base qui contient deja des donnees chiffrees.
Les changements de consentement sont journalises et leur historique ne peut
etre reecrit ou supprime.

## Campagnes

Un editeur ou administrateur peut preparer une campagne : langue, objet,
introduction et de 1 a 20 identifiants d'articles distincts. La campagne ne peut
reprendre que des traductions actuellement publiees dans sa langue. Chaque article
conserve sa revision approuvee, son titre, son resume et son lien public.
Les notes des reporters, sources confidentielles et brouillons sont exclus.
Le message est envoye en texte brut.

Une campagne `draft` est modifiable avec `expected_version`. Chaque modification
produit un nouvel instantane dans l'audit. Seul un administrateur avec
`newsletter.send` peut la mettre en file, et il doit etre different de toute
personne ayant cree ou modifie son contenu. Un administrateur qui prepare sa propre
campagne doit donc la faire valider par un autre administrateur. Le `super_admin`
peut mettre en file sa propre campagne ; l'evenement d'audit indique cette exception.

L'interface `/redaction/newsletter` liste les campagnes et permet aux comptes
autorisés de créer et modifier les brouillons. Le choix des articles publiés
fonctionne par pages et conserve la sélection en changeant de page. La fiche
d'une campagne montre son contenu, les nombres de messages par état et son
historique. Le bouton de mise en file n'est présenté qu'aux comptes ayant
`newsletter.send` qui n'ont pas créé cette campagne ; l'API contrôle aussi
qu'ils n'ont pas modifié son contenu. La mise en file réserve les destinataires
confirmés et le worker se charge de l'envoi. L'annulation exige un motif.

Au moment de la mise en file, les versions d'articles sont controlees a nouveau.
La campagne capture uniquement les abonnes confirmes de sa langue a cet instant.
Un nouvel abonne ulterieur ne recoit pas cette edition. Une audience vide ou
depassant `NEWSLETTER_MAX_RECIPIENTS` provoque un refus complet, sans envoi partiel.
Chaque couple campagne/abonne/generation de consentement est unique.

Apres mise en file, le contenu est fige et le statut reste `queued`. Le champ
`deliveries` indique les nombres de messages `pending`, `sent`, `discarded` et
`failed`, sans exposer les adresses des destinataires. L'audit conserve les versions
de contenu et les actions `created`, `updated`, `queued`, `cancelled`.
Un administrateur peut annuler une campagne avec un motif et la version courante ;
les messages non partis sont abandonnes. Les emails deja envoyes sont conserves
dans les totaux et ne peuvent pas etre rappeles.

Le processus d'envoi controle encore le consentement, la generation et les versions
publiques des articles avant chaque depart. Si un article a ete retire ou republie
dans une autre revision, les messages restants de cette campagne sont abandonnes.
Preparer une nouvelle campagne pour utiliser la nouvelle revision.

## SMTP et processus d'envoi

Le transport reutilise `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USERNAME`,
`SMTP_PASSWORD`, `SMTP_FROM` et TLS/STARTTLS de l'authentification. Renseigner les
valeurs du fournisseur dans `.env` ; ne pas afficher ni versionner ses secrets.
L'API enregistre les messages sans appeler SMTP dans la requete HTTP.

Les parametres supplementaires sont :

| Parametre | Valeur par defaut | Usage |
|---|---|---|
| NEWSLETTER_PUBLIC_BASE_URL | http://127.0.0.1:8000 | Origine publique de l'API pour les liens |
| NEWSLETTER_CONFIRMATION_HOURS | 24 | Validite des confirmations, de 1 a 72 heures |
| NEWSLETTER_MAX_RECIPIENTS | 10000 | Limite d'une audience par campagne |

L'origine doit etre HTTP(S), sans chemin, identifiants, requete ou fragment.
En production, choisir l'origine HTTPS de l'API exposee par le proxy.
Les liens d'articles dans les emails pointent actuellement vers l'API publique.
L'interface web de lecture existe, mais ces liens ne la ciblent pas encore.

Executer le processus pour les confirmations, emails de bienvenue et campagnes :

```powershell
uv run python -m souplas.cli send-newsletter --limit 100
```

Cette commande contacte reellement le fournisseur SMTP et les adresses inscrites.
Elle ne doit etre lancee qu'apres configuration et verification de la campagne.
Le worker commun `uv run python -m souplas.cli mail-worker` traite desormais les
deux files en continu, y compris les reprises. Sans processus d'envoi, les messages
restent en attente. `send-mail` reste dedie aux emails d'authentification.
Voir [Emails transactionnels](EMAILS_TRANSACTIONNELS.md) pour Mailpit et les essais locaux.

Les messages sont reserves par un bail de deux minutes. SMTP s'execute hors des
transactions PostgreSQL ; plusieurs processus peuvent travailler sans traiter
simultanement un bail valide. En cas d'erreur, le processus conserve uniquement le
nom de la classe d'exception, jamais la reponse du fournisseur ou des identifiants.
Par defaut, les nouvelles tentatives sont espacees de 60, 120, 240 puis 480 secondes.
Apres cinq tentatives, le message est marque `failed` et son contenu est efface.
Ces bornes sont configurables par `MAIL_RETRY_SECONDS` et `MAIL_MAX_ATTEMPTS` ;
le delai socket est configurable par `SMTP_TIMEOUT_SECONDS`.
Un bail expire peut etre repris ; un ancien processus ne peut acquitter le nouveau bail.
Les confirmations expirent avec leur lien, les autres messages apres sept jours.

Une interruption apres acceptation par SMTP, avant enregistrement du succes dans
PostgreSQL, peut provoquer un doublon a la reprise. Le `Message-ID` reste identique
pour les tentatives d'un meme message. Un desabonnement ou une annulation ne peut
pas interrompre un email deja en cours de transfert vers SMTP ; les suivants sont bloques.
Les contenus sont effaces apres envoi ou abandon, tandis que les etats et l'audit
restent conserves. Aucun email reel n'est envoye pendant les tests automatises.

## Acces et routes

`newsletter.read` et `newsletter.write` sont attribues explicitement aux roles
editor et admin. `newsletter.send` et `newsletter.subscribers.read` sont reserves
a admin. L'etat du compte et la revocation de session ou de role sont
verifies a chaque operation privee. Seul admin peut consulter les adresses et
l'historique des consentements. Les reponses HTTP utilisent `no-store`.

| Methode | Chemin | Usage |
|---|---|---|
| POST | /subscribe | email, language et consent=true |
| GET / POST | /confirm | Page / validation du token dans le corps JSON |
| GET / POST | /unsubscribe | Page / desabonnement par token |
| GET / POST | /campaigns | Liste / preparation d'une campagne |
| GET / PUT | /campaigns/{id} | Consultation / modification avec expected_version |
| POST | /campaigns/{id}/queue | Mise en file avec expected_version |
| POST | /campaigns/{id}/cancel | Annulation avec expected_version et reason |
| GET | /campaigns/{id}/events | Audit des versions |
| GET | /subscribers | Liste privee, filtres status et language |
| GET | /subscribers/{id}/events | Audit prive des consentements |

Les listes et audits utilisent `limit` de 1 a 100 et `offset` positif ou nul.

## Verification

```powershell
uv run alembic current
uv run alembic check
docker compose exec db psql -U souplas -d souplas -c "\dt newsletter_*"
uv run ruff check .
uv run mypy src
$env:SOUPLAS_TEST_DATABASE = "1"
uv run pytest
Remove-Item Env:SOUPLAS_TEST_DATABASE
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
```

Les tests utilisent des schemas transactionnels isoles, les migrations reelles et
un transport SMTP simule. Le downgrade est refuse des que des abonnements ou
campagnes existent, afin de conserver les consentements et l'historique.
La prochaine etape du MVP est publicite, statistiques et audit.
