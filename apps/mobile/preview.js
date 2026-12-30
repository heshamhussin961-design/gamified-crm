// Local SQLite lab only. No Expo Router, real logins or CRM requests.
import {SafeAreaProvider, SafeAreaView, initialWindowMetrics} from 'react-native-safe-area-context';
import CustomerPanel from './components/CustomerPanel';
import {usePreviewJournal, JournalStatus, LabGate} from './lib/previewJournal';
import React, {useState} from 'react';
import {AppRegistry,StatusBar,useColorScheme} from 'react-native';
import InventoryScreen from './native/InventoryScreen';
function Estate(){
 const [locale,setLocale]=useState('ar');
 const journal=usePreviewJournal();
 const [dark,setDark]=useState(useColorScheme()==='dark');
 return <SafeAreaProvider initialMetrics={initialWindowMetrics}>
  <SafeAreaView style={{flex:1,backgroundColor:dark?'#151e2d':'#dfe5ee'}}>
   <StatusBar barStyle={dark?'light-content':'dark-content'}/>
   <LabGate journal={journal} ar={locale==='ar'} dark={dark} switchLanguage={()=>setLocale(locale==='ar'?'en':'ar')}>
   <InventoryScreen initialLanguage={locale} onLanguageChange={setLocale} CustomerPanel={CustomerPanel} journal={journal} JournalStatus={JournalStatus} theme={dark?'dark':'light'} onThemeChange={mode=>setDark(mode==='dark')} />
   </LabGate>
  </SafeAreaView>
 </SafeAreaProvider>;
}
AppRegistry.registerComponent('main',()=>Estate);
