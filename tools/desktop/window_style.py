"""Build the optional Night guest without replacing the frozen desktop."""
import os
import re

from tools.platform.platform_contract import ROOT,require


def overlay(folder,graphite=False):
    src=ROOT/"ring3/desktop"
    stage=folder/("grafito" if graphite else "noche")
    stage.mkdir()
    paths={name:stage/name for name in ("live.rs","compositor.rs","horizon.rs","spaces.rs","instances.rs","damage.rs")}
    uses={"qemu/live.rs":"live.rs","render/compositor.rs":"compositor.rs",
          "render/horizon.rs":"horizon.rs","workspace/spaces.rs":"spaces.rs",
          "workspace/instances.rs":"instances.rs","surface/damage.rs":"damage.rs"}

    def substitute(raw,a,b):
        require(raw.count(a)==1,"punto de integracion de Noche distinto: "+a[:42])
        return raw.replace(a,b)

    def link(parent,path):
        return os.path.relpath(path,parent).replace("\\","/")

    for relative,name in uses.items():
        original=src/relative
        raw=original.read_text("ascii")
        def relocate(match):
            dest=(original.parent/match[1]).resolve()
            target=paths[uses[dest.relative_to(src).as_posix()]] if dest.is_relative_to(src) and dest.relative_to(src).as_posix() in uses else dest
            return '#[path = "'+link(stage,target)+'"]'
        raw=re.sub(r'#\[path = "([^"]+)"\]',relocate,raw)
        if name=="live.rs":
            raw=substitute(raw,"use call::{request, expect, Reply};",
                "#[path = \""+link(stage,src/"style/geometry.rs")+"\"]\nmod chrome_geometry;\n"+
                "#[path = \""+link(stage,src/"style/palette.rs")+"\"]\nmod palette;\n"+
                "use call::{request, expect, Reply};")
        elif name=="compositor.rs" and graphite:
            raw=re.sub(r'#\[path = ".*?/typeface\.rs"\]\nmod typeface;\n',"",raw,count=1)
        elif name=="horizon.rs":
            start=raw.index("    #[inline(never)]\n    fn landscape")
            stop=raw.index("    #[inline(never)]\n    pub fn draw",start)
            raw=raw[:start]+raw[stop:]
            a=raw.index("        let accent = ")
            b=raw.index("        // Punta en",a)
            raw=raw[:a]+"        self.standard(view);\n"+raw[b:]
            raw=raw.replace("const ICE: u32 = 0xe6eaff;\n","").replace("        let p = view.page as i32;\n","")
            if graphite:
                a=raw.index("    fn label(")
                b=raw.index("    #[inline(never)]\n    pub fn draw",a)
                raw=raw[:a]+raw[b:]
            raw=raw.replace("use super::{Canvas, Spaces};","use super::{Canvas, Spaces};\n"+
                "#[path = \""+link(stage,src/("style/graphite.rs" if graphite else "style/chrome.rs"))+"\"]\nmod chrome;")
        elif name=="spaces.rs":
            a=raw.index("            #[cfg(not(app_doom_preview))]\n            14 if s.y < 48")
            b=raw.index("            #[cfg(not(app_doom_preview))]\n            14 if !(166",a)
            raw=raw[:a]+'''            14 if matches!(crate::chrome_geometry::top(s.x,s.y),Some(2)) => 11,
            14 if matches!(crate::chrome_geometry::top(s.x,s.y),Some(3)) => 12,
            14 if crate::chrome_geometry::dock(s.x,s.y).is_some() => {
                crate::chrome_geometry::dock(s.x,s.y).unwrap_or(0)
            }
'''+raw[b:]
        elif name=="instances.rs":
            raw=substitute(raw,"pub fn event(view:","#[inline(never)]\npub fn event(view:")
            raw=substitute(raw,"    let changed = view.input(word);",'''    let changed = view.input(word);
    let hover = crate::chrome_geometry::hover;
    let new = view.seat();
    let active = view.active();
    let hover_changed = hover(old.x,old.y,old.panel,active)!=hover(new.x,new.y,new.panel,active);
    let word = if hit {
        let w=hover(old.x,old.y,old.panel,active);
        match w {
            10 => 0x1013d,
            11 => 0x1013e,
            14 => 0x1013f,
            _ => word,
        }
    } else { word };''')
            raw=substitute(raw,"        Damage::cursor(old.y,view.seat().y)","        if hover_changed { Damage::hover(old.y,new.y) } else { Damage::cursor(old.y,new.y) }")
        elif name=="damage.rs":
            raw=substitute(raw,"pub const APP: Self = Self::band(168, 388);","pub const APP: Self = Self { first: 168..388, second: 529..569 };")
            raw=substitute(raw,"first: 17..31, second: 167..375","first: 8..40, second: 167..388")
            raw=substitute(raw,"if panel_changed { 17 }","if panel_changed || old<48 || new<48 { 8 }")
            raw=substitute(raw,"    pub fn cursor(old: i16, new: i16)",'''    pub fn hover(old: i16, new: i16) -> Self {
        Self::band((old.min(new)-44).max(0) as u16, (old.max(new)+48).min(600) as u16)
    }

    pub fn cursor(old: i16, new: i16)''')
        if graphite and name=="live.rs":
            raw=raw.replace("mod palette;","#[allow(dead_code)]\nmod palette;")
        paths[name].write_text(raw,"ascii",newline="\n")
    return paths["live.rs"].relative_to(ROOT).as_posix()
