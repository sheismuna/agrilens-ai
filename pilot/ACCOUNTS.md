# Farmer accounts and diagnosis history

Visitors can check a maize leaf without an account. Farmers create an
account with an email address in Amazon Cognito. After signing in, they
can check a leaf, select **Save diagnosis**, and reopen or delete it
under **My diagnoses**. Saving runs the check again and stores the result
shown after the save. The app keeps a photo only when the farmer selects
the photo option. Sign in before choosing a photo to keep the upload
in memory throughout the check.

The browser uses an OAuth authorization code with PKCE and retains a
short-lived access token for the current tab. The API verifies signature,
expiry, issuer, client and token type. It uses the authenticated subject
for every DynamoDB and S3 operation. It does not accept a farmer ID from
the browser. S3 blocks public access, encrypts saved images, strips source
metadata before upload through the app, and expires saved images after
30 days. Text records remain available until the farmer deletes them.

The production and validation stacks use separate pools, tables and
buckets. The runtime uses the production resources through private
endpoints and IAM grants specific to that table and bucket. Cognito's
hosted sign-in page manages confirmation and password recovery.

GitHub Actions checks bearer token and record isolation on pull requests.
On main it additionally creates two temporary users in the AWS validation
pool, performs save, list, reopen, photo and delete requests against the
application handler with real AWS services, then removes the test users
and records. This uses a synthetic photo and a fixed model response.
The subsequent Docker smoke check verifies classifier startup. Production
releases check the public app, health and account configuration.
