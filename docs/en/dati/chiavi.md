# The keys: which ones you need and how to get them

You need no key to look at the map or read this wiki. Keys are only for those who install the full version, and only for two sources. They are free and personal.

- **Copernicus**, for the satellite check and the NO₂ images.
- **ENTSO-E**, to compute the grid intensity by zone again. It is optional.

All the other sources can be read without registering. The project uses no keys for artificial intelligence models.

## Where they go

In the `.env` file, in the project folder. Create it by copying the example:

    cp .env.example .env

That file stays on your computer: it is left out of the repository. Do not send it to anyone and do not paste its content in a report. After a change, `make run` restarts the program with the new values.

## Copernicus

You get two values: an identifier and a secret.

1. Register at [dataspace.copernicus.eu](https://dataspace.copernicus.eu): "Login" button, then "Register".
2. Open the [Sentinel Hub dashboard](https://shapps.dataspace.copernicus.eu/dashboard/), "User Settings" tab, "OAuth clients" section, "Create" button. Choose a name and an expiry date.
3. Copy the two values into `.env` at once. The secret is shown only once.

        CDSE_CLIENT_ID=your identifier
        CDSE_CLIENT_SECRET=your secret

4. Start a calculation and check that the satellite check was run, as the [guide](../guida.md) explains.

The free quota is 10,000 processing units a month. The latest published check used {{s:verification.cdse_usage.processing_units|0}}. Official instructions: [authentication](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/Authentication.html) and [quotas](https://documentation.dataspace.copernicus.eu/Quotas.html).

If the secret expires or you lose it, create a new one on the same page. What these data are for is explained on the [Copernicus](copernicus.md) page.

## ENTSO-E

You get a single value, the *token*. You have to ask for it by email.

1. Register at [transparency.entsoe.eu](https://transparency.entsoe.eu): "Login", then "Register". Confirm the address from the message you receive.
2. Write to transparency@entsoe.eu with the subject "RESTful API access" and, in the text, the address you registered with. **Without this step the button to create the token does not appear.**
3. Wait for the confirmation: according to the help centre it arrives within three working days.
4. Log in again, open "My Account Settings" and press "Generate a new token".
5. Put the token in `.env` and turn on personal mode:

        ENTSOE_API_TOKEN=your token
        DC_MONITOR_PERSONAL_DATA=1

Official instructions: [how to get the token](https://transparencyplatform.zendesk.com/hc/en-us/articles/12845911031188-How-to-get-security-token). The hourly values computed with your token are for personal use and must not be published; the project publishes only yearly and monthly means: the [ENTSO-E](entsoe.md) page explains why.

## The database password

It is not a key to ask for: you choose it, and it is the only value required to start the full version. It must be long and random, with digits and letters only:

    openssl rand -hex 32

The result goes in `DC_MONITOR_DB_PASSWORD`. A character such as `/` would break the connection address.

## Without keys

- **Without Copernicus** the estimate is still computed. The site check and the NO₂ images are missing.
- **Without ENTSO-E** nothing changes in the estimate. The zone means already published stay visible.
