#import <AppKit/AppKit.h>
#import <Preferences.h>

@interface Localization : NSObject <PrefsModule, NSTableViewDataSource, NSTableViewDelegate, NSTabViewDelegate>
{
  NSImage *image;
  NSView *view;
  NSTabView *tabs;
  NSMutableArray *languages, *replacements;
  NSArray *allLanguages, *visibleSources;
  NSMutableArray *editedLanguages;
  NSTableView *languageList, *languageEditor, *replacementList, *sourceList;
  NSTextField *languageNotice, *regionNotice, *sourceNotice, *toggleShortcut, *nextShortcut;
  NSButton *removeReplacement, *showAllRegions, *inputIndicator, *keyboardShortcuts;
  NSPopUpButton *sorting, *spelling, *wordBreak, *doubleQuotes, *singleQuotes;
  NSPopUpButton *region, *calendar, *firstDay, *currency, *units;
  NSPopUpButton *currentSource;
  NSMatrix *sourceScope;
  NSSearchField *sourceSearch;
  NSMutableArray *dateExamples, *timeExamples, *numberExamples;
  NSDictionary *sourceState;
  BOOL sourceWorking;
}
@end
