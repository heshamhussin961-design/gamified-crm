import { createContext, useContext, useLayoutEffect, useMemo, useState } from 'react';
import { theme, type ThemeConfig } from 'antd';
import { firstMode, initialMode, applyMode, type Mode } from './appearance';

const Ctx = createContext<{mode:Mode; toggle:()=>void}>({ mode:firstMode, toggle:()=>{} });
export function ThemeModeProvider({ children }: { children: React.ReactNode }) {
  const [mode, setMode] = useState<Mode>(initialMode);
  useLayoutEffect(() => { applyMode(mode); }, [mode]);
  const value = useMemo(()=>({mode,toggle:()=>setMode(m=>m==='dark'?'light':'dark')}),[mode]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
export const useThemeMode = () => useContext(Ctx);

export function useWorkspaceTheme(mobile=false): ThemeConfig {
  const {mode}=useThemeMode();
  return useMemo(()=>{
    const dark=mode==='dark';
    const ink=dark?'#e6edf7':'#192941', muted=dark?'#b3c3d9':'#455873';
    const paper=dark?'#1e293b':'#eff3f7', base=dark?'#151e2d':'#dfe5ee';
    const edge=dark?'#35455d':'#cbd5e2', row=dark?'#253348':'#e5ebf3';
    const active=dark?'#2c4165':'#d7e3fa', link=dark?'#a6c4ff':'#2453af';
    return {
      algorithm:dark?theme.darkAlgorithm:theme.defaultAlgorithm,
      token:{
        fontFamily:"'IBM Plex Sans Arabic', Tahoma, Arial, sans-serif", fontSize:14,
        borderRadius:10, borderRadiusLG:16, controlHeight:mobile?42:36,
        colorPrimary:dark?'#416ad1':'#315ec9', colorPrimaryHover:dark?'#5073d4':'#254eb4',
        colorLink:link, colorLinkHover:dark?'#c0d7ff':'#1d479e',
        colorBgBase:base, colorBgLayout:base, colorBgContainer:paper,
        colorBgElevated:dark?'#263449':'#f2f5f9', colorBgSpotlight:'#34425c',
        colorText:ink,colorTextHeading:ink,colorTextSecondary:muted,colorTextTertiary:muted,
        colorTextDescription:muted,colorTextPlaceholder:dark?'#a4b7cf':'#52637b',
        colorBorderSecondary:edge,colorBorder:dark?'#475b75':'#b8c5d7',
        colorSplit:edge,colorFillAlter:row,colorFillQuaternary:row,
        colorPrimaryBg:active,colorPrimaryText:link, colorTextLabel:muted,
      },
      components:{
        Table:{headerBg:row,headerColor:muted,rowHoverBg:row,rowSelectedBg:active},
        Button:{primaryShadow:'none',defaultShadow:'none',defaultBg:paper},
        Select:{optionSelectedBg:active,optionSelectedColor:link},
        Segmented:{trackBg:row,itemSelectedBg:paper,itemSelectedColor:ink},
        Menu:{itemSelectedBg:active,itemSelectedColor:link},
        Tooltip:{colorTextLightSolid:'#f4f7fd'},
      },
    };
  },[mode,mobile]);
}
