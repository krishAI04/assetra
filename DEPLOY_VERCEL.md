# Moving Assetra to Vercel

Vercel runs the app only when someone visits, Neon holds the database and Cloudflare R2 holds uploaded documents.

## 1. Neon (database)
1. Create a free project at neon.tech. Pick **AWS Europe Central 1 (Frankfurt)**, next to the `fra1` region in `vercel.json`.
2. Copy the **pooled** connection string. It starts with `postgresql://` and ends with `sslmode=require`.

## 2. Cloudflare R2 (documents)
1. Create a bucket called `assetra-documents`. Keep it private: do not turn on public access.
2. Create an R2 API token with **Object Read & Write** for this bucket only.

## 3. Vercel (the app)
1. Import the GitHub repository. Vercel finds Django on its own.
2. Add these environment variables before the first deploy:

| Name | Value |
|---|---|
| `DJANGO_SECRET_KEY` | A new random key (command below) |
| `DATABASE_URL` | The Neon connection string |
| `R2_BUCKET` | `assetra-documents` |
| `R2_ENDPOINT_URL` | `https://<cloudflare account id>.r2.cloudflarestorage.com` |
| `R2_ACCESS_KEY_ID` | From the R2 token |
| `R2_SECRET_ACCESS_KEY` | From the R2 token |

Make the key with:

```
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```

Every deploy runs `python manage.py migrate` by itself. Set the variables for **Production** only, so
test deploys from other branches cannot change the real database.

## Good to know
- Uploads above about 4 MB fail on Vercel, because it limits the size of each request.
- Accounts and records on Render are not copied. Export them first if any matter.
- Without these variables the app still runs locally on SQLite and the `media` folder, as before.
