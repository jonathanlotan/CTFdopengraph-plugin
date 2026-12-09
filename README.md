# Link Preview for CWF

A plugin for CWF (CTF Website Framework, derived from CTFd). Choose what people
see when a link to your CWF site is pasted into WhatsApp, Slack, LinkedIn,
Discord or any other app that shows a preview card.

The plugin adds a **Link Preview** page to the admin panel where you set the
card's title, description and image, and see the result as you type. It works
with any theme and needs no code or theme changes.

Under the hood it sets the page's Open Graph and Twitter Card tags (`og:title`,
`og:description`, `og:image`, `twitter:card` and so on).

## Install

Clone this repository into CWF's plugins folder, under the name
`ctfd_plugin_opengraph`, then restart CWF:

```bash
git clone https://github.com/jonathanlotan/CTFdopengraph-plugin CWF/plugins/ctfd_plugin_opengraph
```

There is nothing else to install.

This version needs CWF: it imports from the `CWF` package and will not load on
a site that still uses the old `CTFd` package name. For such a site, use commit
`1a7f7f6`, the last one before the rename.

To remove the plugin, delete that folder and restart. If you uploaded an image,
remove it on the Link Preview page first so that its file is deleted too.

## Use

1. Sign in as an admin and open **Plugins → Link Preview** in the admin panel
   (or go to `/admin/opengraph`).
2. Fill in what you want to change:
   - **Title** and **Description**: the text of the card.
   - **Image**: upload a picture, or paste a link to one. PNG, JPEG, GIF or
     WebP, up to 5 MB. 1200 × 630 pixels fits most apps.
   - **Describe the image**: read aloud to people who use a screen reader.
   - **Card size**: a large picture or a small thumbnail.
3. Press **Save**.

Anything you leave empty stays as your theme already has it. Leave the title
and description empty and set only an image, for example, and each page keeps
its own title and description with your picture next to them.

### Good to know

- The card applies to every page visitors can see. The admin panel, the API and
  CWF's own "I solved a challenge" share pages are left alone.
- Apps keep a copy of a card once they have fetched it. After a change, a link
  that was already shared can show the old card for a few days. Most apps have a
  tool to refresh it, such as Facebook's Sharing Debugger and LinkedIn's Post
  Inspector.
- Apps can only fetch the card from a site they can reach. A site on
  `localhost` or behind a login wall will not show a preview.

## How it works

After CWF renders a page, the plugin removes the preview tags it has a value
for from the page's `<head>` and adds its own. Pages without any preview tags
get them added; pages that already have some keep the ones you did not
override. If anything goes wrong while doing this, the page is served exactly
as CWF made it.

The settings are stored in CWF's own config table under `opengraph_settings`.
An uploaded image is kept with CWF's other uploads, so it works with both the
filesystem and S3 upload providers and is included in exports. It is served
from `/opengraph/image/...`, a public address that only ever returns the
current card image. CWF's own `/files/` address sends every file as a
download, which preview apps handle less reliably than a plain picture.

See [docs/design.md](docs/design.md) for the reasoning behind this approach.

## Tests

The tests run inside a CWF checkout, using CWF's own test helpers. With the
plugin installed as above, from the CWF root:

```bash
pytest CWF/plugins/ctfd_plugin_opengraph/tests
```

## License

[Apache License 2.0](LICENSE), the same license as CWF and CTFd.
