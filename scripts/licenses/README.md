# Additional licence notices

Some dependencies leave out credits or licence terms for code they reuse.
We keep the missing notices here so they reach people who receive PlanJa or visit its documentation.

## Viewer

The [frontend build](../notices.py) adds these notices to [THIRD_PARTY.md](../../THIRD_PARTY.md) and offline HTML exports.

| File | Why we include it |
| --- | --- |
| [dom-to-image.txt](dom-to-image.txt) | `html-to-image` reuses code from [dom-to-image](https://github.com/tsayen/dom-to-image/blob/2.6.0/LICENSE). |
| [jquery.txt](jquery.txt) | `extend` adapts the `extend` function from [jQuery](https://github.com/jquery/jquery/blob/1.6.1/MIT-LICENSE.txt). |
| [markdown-rs.txt](markdown-rs.txt) | `micromark-util-edit-map` and `micromark-extension-gfm-table` port [EditMap](https://github.com/wooorm/markdown-rs/blob/1506572f/src/util/edit_map.rs) from [markdown-rs](https://github.com/wooorm/markdown-rs/blob/1506572f/license). |

## Documentation site

The [notices page](../../docs/third-party.md) includes these files alongside the notices supplied by Zensical.
The links point to the texts we reviewed. The theme does not identify every helper’s exact version.

| File | Source |
| --- | --- |
| [clipboard.txt](theme/clipboard.txt) | [Clipboard](https://github.com/zenorocha/clipboard.js/blob/v2.0.11/LICENSE), which shares its MIT notice with `good-listener`, `delegate` and `select` |
| [tiny-emitter.txt](theme/tiny-emitter.txt) | [tiny-emitter](https://github.com/scottcorgan/tiny-emitter/blob/2.1.0/LICENSE) |
| [escape-html.txt](theme/escape-html.txt) | [escape-html](https://github.com/component/escape-html/blob/v1.0.3/LICENSE) |
| [focus-visible.txt](theme/focus-visible.txt) | [focus-visible](https://github.com/WICG/focus-visible/blob/v5.2.1/LICENSE.md) |
| [w3c.txt](theme/w3c.txt) | [Full W3C licence](https://www.w3.org/Consortium/Legal/2015/copyright-software-and-document) referenced by `focus-visible` |
| [rxjs.txt](theme/rxjs.txt) | [RxJS](https://github.com/ReactiveX/rxjs/blob/7.8.2/LICENSE.txt) |
| [tslib.txt](theme/tslib.txt) | [tslib](https://github.com/microsoft/tslib/blob/v2.9.1/LICENSE.txt), a dependency of RxJS |

## When to update these files

When you [update dependencies](../../docs/contributing.md#update-dependencies), check the affected notices against the new release.
Update the text and source link together. Remove a file and its references only when we stop shipping the code
or the build already includes the complete notice from the dependency.
