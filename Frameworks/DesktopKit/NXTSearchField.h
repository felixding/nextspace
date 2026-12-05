/* SPDX-License-Identifier: GPL-2.0-or-later */

#import <AppKit/NSSearchField.h>

// A native search field with the NEXTSPACE desktop appearance.
@interface NXTSearchField : NSSearchField

// Passing nil ends the search. An empty list keeps Return routed to the search action.
- (void)setResultTitles:(NSArray<NSString *> *)titles;
- (NSInteger)selectedResultIndex;
// User selection changes are sent to the field's target. A click or Return sends its action.
- (void)setResultSelectionAction:(SEL)action;

@end
