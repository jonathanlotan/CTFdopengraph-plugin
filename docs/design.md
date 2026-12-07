# Design: link preview (Open Graph) plugin for CTFd

Date: 2026-12-07

## Intent

When someone pastes a link to the site into a chat app or social network, the
app shows a preview card: a picture, a title and a line of text. The site
owner wants to choose what that card shows, from the admin panel, without
touching code or the theme.

## Goals

- An admin page with a title, a description and an image (uploaded or linked),
  plus a choice between a large picture card and a small thumbnail.
- A live preview of the card on that page.
- Works on any CTFd theme, including ones that already print their own
  preview tags and ones that print none.
- A blank field changes nothing: the theme's own value for that field stays.

## Non-goals

- Different cards for different pages. The settings apply site-wide.
- Changing the browser tab title or the search-engine `description` tag.
- Generating images.

## Anti-goals

- Breaking a page. If the plugin cannot safely rewrite a response it must
  leave it exactly as it was.
- Replacing the cards CTFd generates for "I solved a challenge" share links.

## Approaches considered

1. **Rewrite the finished page** (chosen). After CTFd renders an HTML page,
   the plugin removes the preview tags it has a value for and adds its own
   inside `<head>`. Needs no theme change, so it works everywhere. Costs one
   pass over each HTML page.
2. **Have the theme read the plugin's settings.** Cleanest output, but every
   theme would need editing, and the plugin could not be dropped into a stock
   CTFd.
3. **Write tags into CTFd's "theme header" setting.** No rewriting, but it
   would fight with whatever the admin already keeps there and cannot remove
   tags a theme prints itself, so cards would carry two conflicting values.

## Behaviour

Settings are stored in one CTFd config value, `opengraph_settings`, as JSON
with the fields `title`, `description`, `image`, `image_alt` and `card`
(`large` or `small`, default `large`). One JSON value rather than one config
row per field, because CTFd turns a config value of `123` into a number and
`true` into a boolean when reading it back.

`image` holds either an absolute `http(s)` URL or the location of a file
uploaded through CTFd's own uploader.

For each HTML page served to visitors:

- `og:title` / `twitter:title` are replaced when a title is set.
- `og:description` / `twitter:description` are replaced when a description is
  set.
- `og:image` / `twitter:image` (and `og:image:alt`) are replaced when an image
  is set, and `twitter:card` is set to match the card size.
- `og:type`, `og:site_name` and `og:url` are added only if the page has none.

Pages left alone: the admin panel, API responses, anything that is not a
successful HTML page, and CTFd's `/share/...` pages.

Uploads accept PNG, JPEG, GIF and WebP up to 5 MB. Uploading a new image or
removing the image deletes the old uploaded file.

## Left to the builder

Markup and styling of the admin page, exact help text, test layout.
