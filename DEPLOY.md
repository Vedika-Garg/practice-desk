# Private demo deployment

Use a fresh demo database and synthetic data. A private GitHub repository keeps the code private. A normal Render web service has an internet-facing URL, including its signup page. Keep the app local until you intend to expose that URL.

1. In GitHub Desktop select the practice-desk repository on main. Verify the latest QA commit and use **Push origin**. Check the repository still shows Private. If a Render service already tracks this branch with automatic deployment, configure the service before pushing.
2. In Neon select the intended project, branch and empty database. In **Connect**, choose the database owner, turn off pooling, and copy the complete PostgreSQL URI including TLS parameters. The migrations enable vector. Use the database owner for this first migration. Never paste the URI into Git, chat or a screenshot.
3. In Render choose **New > Web Service** and connect the private repository, or open the existing web service. Choose main, Docker, repository root, Dockerfile path ./Dockerfile, and health check /health. Leave the Docker command blank. Use the same region as Neon when possible. The image builds the UI, runs migrations and starts the API and worker. No separate static site is needed.
4. Set the following environment variables before the first launch. A fresh database is important because startup seeding skips an existing demo owner.

| Variable | Value |
|---|---|
| DATABASE_URL | Neon URI from step 2 |
| COOKIE_SECURE | true |
| DEMO_FAILURE | 0 for normal operation. Use 1 only for a controlled retry demonstration |
| SEED_DEMO | 1 for initial setup |
| DEMO_CLIENTS | Juniper Transit&#124;Meridian Venue Works&#124;Cedar Fulfilment |
| DEMO_OWNER_PASSWORD | Unique random password of at least 16 characters |
| DEMO_ACCOUNTANT_PASSWORD | A different random password |
| DEMO_CLIENT_PASSWORD | A different random password |
| DEMO_INDEPENDENT_PASSWORD | A different random password |
| GEMINI_API_KEY | Optional. Leave unset to reproduce the local QA run |

Use literal vertical bars between the three client names, with no spaces around the bars. Store the passwords privately. With Gemini enabled the service sends document content to an external provider and results can differ. Use a separate test database for that path. Select the provider before uploading because existing vectors are model-specific.

5. Deploy and check logs for successful migrations and demo setup. Open /health and confirm status ok and service Practice Desk. Log in as owner@example.com. Verify all three workspaces before inviting anyone. Then set SEED_DEMO to 0 and remove the four password variables. Save and redeploy. This preserves the users in Neon.
6. Upload each of the first three folders into its matching workspace. Use a fourth, separate workspace for the extra samples. Wait for Ready. The deliberately truncated PDF should fail extraction. Check the timber difference, the agreement citation on page 13 and a repeated question for cache hit. Sign in separately as accountant@example.com and confirm the middle workspace is absent. The other logins are client@example.com and independent@example.com.
7. If an earlier build already processed the files, use a fresh workspace or a new demo database to test new extraction. Uploading identical bytes in the same workspace reuses the old document. Keep the previous database intact until you verify the new deployment.

Free Render services can sleep after 15 minutes without inbound requests. Background processing pauses during sleep. Check memory during the first handwritten PDF. If the worker is killed for memory, use an instance with more RAM. See EVALUATION.md for the hosted sample run. It does not establish a production throughput guarantee.

See [Render Docker](https://render.com/docs/docker), [free service limitations](https://render.com/docs/free) and [Neon connection instructions](https://neon.com/docs/connect/connect-from-any-app).
