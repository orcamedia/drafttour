// What TALK says, with a small list of words in German
(async()=>{
  await TALK.use('de',{'Add door':'Tür hinzufügen','Kitchen':'Küche','Bedroom':'Schlafzimmer','{1} rooms':'{1} Räume','{1} room':'{1} Raum','Moved to {1}':'Verschoben nach {1}','Scale corrected by {1}%':'Maßstab um {1}% korrigiert',
    'the plan is now {1} × {2} mm':'der Plan hat jetzt {1} × {2} mm','{1} of {2}':'{1} von {2}','Drag it.':'Ziehen Sie es.','Undo removes it.':'Rückgängig entfernt es.','laid flat':'flach gelegt','Curved wall{1}':'Gebogene Wand{1}','{1} written size{2} that agree{3}':'{1} passende Maßangaben{2}{3}'});
  const says={'Add door':'Tür hinzufügen',' Add door\n':' Tür hinzufügen\n','Bedroom 2':'Schlafzimmer 2','Bedroom 3 2':'Schlafzimmer 3 2','. Drag it. Undo removes it.':'. Ziehen Sie es. Rückgängig entfernt es.','12 rooms':'12 Räume','1 room':'1 Raum','Moved to Kitchen':'Verschoben nach Küche','Moved to Bedroom 2 · 3 of 4':'Verschoben nach Schlafzimmer 2 · 3 von 4',
    'Scale corrected by 3% · the plan is now 12,000 × 8,000 mm':'Maßstab um 3% korrigiert · der Plan hat jetzt 12,000 × 8,000 mm','Drag it. Undo removes it.':'Ziehen Sie es. Rückgängig entfernt es.','Curved wall, laid flat':'Gebogene Wand, flach gelegt',
    'Board of Directors':'Board of Directors','Villa Coral':'Villa Coral','3 written sizes that agree':'3 passende Maßangaben','1 written size that agrees':'1 passende Maßangaben','1200':'1200','mm':'mm'};
  for(const [text,want] of Object.entries(says))assert.equal(TALK.say(text),want);
  await TALK.use('en');
  assert.equal(TALK.say('Add door'),'Add door');
  assert.equal(TALK.say('Rooms'),'Rooms');
  return 'speech ok';
})();
