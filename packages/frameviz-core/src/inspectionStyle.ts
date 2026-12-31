export const inspectionStyle = `
.fvi{position:absolute;inset:0;overflow:hidden;z-index:60;pointer-events:none;outline:none;color:var(--fv-ink);font:13px/1.42 system-ui,sans-serif;color-scheme:var(--fv-scheme)}
.fvi [hidden]{display:none!important}
.fvi *{box-sizing:border-box}
.fvi .fv-bar,.fvi .fv-pane{position:absolute;pointer-events:auto;border-radius:12px;border:1px solid var(--fv-line);box-shadow:0 6px 24px #18314c1a;background:var(--fv-panel)}
.fvi .fv-bar,.fvi .fv-tools,.fvi .fv-row,.fvi .fv-field,.fvi .fv-name{display:flex;align-items:center;gap:5px}
.fvi .fv-bar{left:12px;padding:4px;max-width:96%;z-index:3}
.fvi .fv-pane{display:flex;flex-direction:column;gap:7px;padding:10px;overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;overflow-wrap:anywhere;overflow-anchor:none}
.fvi .fv-pane>*{flex-shrink:0}
.fvi .fv-pane>.fv-list{flex-shrink:1}
.fvi .fv-tools{flex-wrap:wrap}
.fvi .fv-tools>strong,.fvi .fv-name>span:first-child{flex:1;min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.fvi button,.fvi input,.fvi textarea{font:inherit;color:inherit;border:1px solid transparent;border-radius:6px;padding:5px 8px;background:var(--fv-field);min-height:29px}
.fvi button{cursor:pointer;font-weight:550;font-size:12px}
.fvi button:hover:enabled,.fvi button:focus-visible,.fvi [aria-expanded=true]{color:var(--fv-accent);background:var(--fv-tint)}
.fvi button:disabled{opacity:.58;cursor:default}
.fvi input,.fvi textarea{width:100%;border-color:var(--fv-line);padding:7px}
.fvi :focus-visible,.frameviz-widget-panel :focus-visible{outline:2px solid var(--fv-accent);outline-offset:-2px}
.fvi .fv-accent,.fvi [data-testid=inspect-focus]:enabled{color:var(--fv-panel);background:var(--fv-accent)}
.fvi .fv-warn,.fvi .fv-icon[data-testid=status-016]{color:var(--fv-warn)}
.fvi .fv-list{overflow:auto;min-height:46px;scrollbar-width:thin}
.fvi .fv-row{position:relative;border-radius:6px;height:26px;gap:0}
.fvi .fv-row::before,.fvi .fv-branch::after,.fvi .fv-leaf::after{content:"";position:absolute;pointer-events:none;background:var(--fv-line)}
.fvi .fv-row::before{left:var(--fv-stem-x);top:100%;height:var(--fv-stem,0);width:1px;z-index:1}
.fvi .fv-branch::after,.fvi .fv-leaf::after{left:var(--fv-parent-x);top:50%;width:4px;height:1px}
.fvi .fv-leaf::after{width:6px}
.fvi .fv-row[aria-current=true]{background:var(--fv-tint);color:var(--fv-accent)}
.fvi .fv-row button{background:none;height:26px;min-height:0;padding:2px;width:20px}
.fvi .fv-name{flex:1;min-width:0;text-align:left}
.fvi .fv-ordinal{flex:none;border:1px solid var(--fv-line);border-radius:5px;padding:0 4px;font:600 11px/16px system-ui,sans-serif;font-variant-numeric:tabular-nums}
.fvi .fv-icon{flex:none;width:15px;height:15px;color:var(--fv-muted);margin-right:4px}
.fvi small{font-size:11px;display:block;color:var(--fv-muted)}
.fvi .fv-head{position:sticky;top:-10px;padding:5px 0;background:var(--fv-panel);z-index:1;border-bottom:1px solid var(--fv-line);cursor:grab;touch-action:none;user-select:none}
.fvi .fv-head:before{content:'⠿';color:var(--fv-muted)}
.fvi .fv-head button{background:transparent}
.fvi .fv-data{font-size:12px}
.fvi .fv-field{min-height:24px;justify-content:space-between;position:relative}
.fvi .fv-field>span:first-child{color:var(--fv-muted);flex:none}
.fvi .fv-field>span+span{text-align:right;min-width:0;user-select:text;font-variant-numeric:tabular-nums}
.fvi details{border-top:1px solid var(--fv-line);margin:5px 0}
.fvi summary{cursor:pointer;font-weight:650;padding:7px 0}
.fvi .fv-numbers{max-width:100%;overflow-x:auto;overscroll-behavior-x:contain;scrollbar-width:thin}
.fvi table{width:100%;table-layout:auto;white-space:nowrap;overflow-wrap:normal;border-spacing:0;background:var(--fv-field);border-radius:7px;font:11px/2 ui-monospace,Menlo,Consolas,monospace}
.fvi td{font-variant-numeric:tabular-nums;text-align:right;padding:0 3px}
.fvi td:first-child{text-align:left;font:11px/1.3 system-ui;color:var(--fv-muted);padding-left:6px}
.fvi tr:first-child{color:var(--fv-muted);font-size:10px}
.fvi pre{white-space:pre-wrap;user-select:text;background:var(--fv-field);padding:8px}
.fvi .fv-field>.fv-trail{overflow-x:auto;white-space:nowrap;scrollbar-width:none;touch-action:pan-y;overscroll-behavior-x:contain;padding:3px 10px}
.fvi .fv-field>.fv-trail[tabindex="0"]{cursor:grab;user-select:none;text-align:left;flex:1}
.fvi .fv-trail::-webkit-scrollbar{display:none}
.fvi .before:before,.fvi .after:after{position:absolute;right:0;content:'›';font-weight:bold;color:var(--fv-accent);background:var(--fv-panel);width:10px;pointer-events:none}
.fvi .before:before{right:auto;left:var(--trail-start);content:'‹'}
.fvi .before .fv-trail{order:2}
.fvi .moving{cursor:grabbing!important}
.fvi .fv-axis{position:absolute;pointer-events:none;clip-path:circle(49%);background:transparent;width:90px;height:90px}
.fvi .fv-outline{position:absolute;pointer-events:none}
.fvi .fv-mark{position:absolute;background:#ffbe4a;border:2px solid #fff;box-shadow:0 0 0 1px #5f3511;border-radius:100%;width:9px;height:9px;transform:translate(-50%,-50%)}
.fvi .fv-note{position:sticky;bottom:0;background:var(--fv-tint);border-radius:6px;padding:4px;color:var(--fv-accent);font-size:12px}
.fvi .fv-note:empty{display:none}
`;
