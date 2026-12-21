#import <Foundation/Foundation.h>

static void Check(BOOL condition, NSString *message)
{
  if (!condition) {
    fprintf(stderr, "%s\n", [message UTF8String]);
    exit(1);
  }
}

int main(void)
{
  @autoreleasepool {
    NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
    (void)[NSLocale autoupdatingCurrentLocale];
    [defaults removeVolatileDomainForName:NSArgumentDomain];
    [defaults setVolatileDomain:@{
      @"Locale":@"en_US", @"AppleCollationOrder":@"sv_SE", @"NSMeasurementUnit":@"Centimeters",
      @"NXTFirstWeekday":@3, @"AppleICUDateFormatStrings":@{@"1":@"yyyy.MM.dd"},
      @"AppleICUTimeFormatStrings":@{@"1":@"HH-mm"},
      @"AppleICUNumberSymbols":@{@"decimal":@"@", @"group":@"_", @"currencyDecimal":@":", @"currencyGroup":@"'"}
    } forName:NSArgumentDomain];
    [[NSNotificationCenter defaultCenter] postNotificationName:NSUserDefaultsDidChangeNotification object:defaults];
    Check([[[NSLocale currentLocale] localeIdentifier] hasPrefix:@"en_US"], @"Regional locale is unavailable");
    Check([[[NSLocale currentLocale] objectForKey:NSLocaleUsesMetricSystem] boolValue], @"Measurement override is ignored");
    Check([[NSCalendar currentCalendar] firstWeekday] == 3, @"The chosen first weekday is ignored");
    Check([@"ä" localizedCompare:@"z"] == NSOrderedDescending, @"Independent Swedish collation is ignored");

    NSDate *date = [NSDate dateWithTimeIntervalSince1970:1704067200];
    NSDateFormatter *fmt = [[NSDateFormatter alloc] init];
    [fmt setTimeZone:[NSTimeZone timeZoneForSecondsFromGMT:0]];
    [fmt setDateStyle:NSDateFormatterShortStyle];
    Check([[fmt stringFromDate:date] isEqual:@"2024.01.01"], @"Customized short date is ignored");
    Check([[fmt dateFormat] isEqual:@"yyyy.MM.dd"], @"Date format readback differs from its pattern");
    [fmt setTimeStyle:NSDateFormatterShortStyle];
    NSString *combined = [fmt stringFromDate:date];
    Check([combined containsString:@"2024.01.01"] && [combined containsString:@"00-00"], @"Combined date/time format lost an override");
    [fmt setDateFormat:@"yyyy"];
    Check([[fmt stringFromDate:date] isEqual:@"2024"], @"An explicit application format was overridden");
    [fmt release];

    NSNumberFormatter *number = [[NSNumberFormatter alloc] init];
    [number setNumberStyle:NSNumberFormatterDecimalStyle];
    [number setUsesGroupingSeparator:YES];
    Check([[number stringFromNumber:@1234.5] isEqual:@"1_234@5"], @"Number separators are ignored");
    [number setGroupingSeparator:@"*"];
    Check([[number stringFromNumber:@1234.5] isEqual:@"1*234@5"], @"An explicit application separator was overridden");
    [number release];
    NSNumberFormatter *money = [[NSNumberFormatter alloc] init];
    [money setNumberStyle:NSNumberFormatterCurrencyStyle];
    [money setUsesGroupingSeparator:YES];
    NSString *currency = [money stringFromNumber:@1234.5];
    Check([currency containsString:@"1'234:50"], @"Currency separators are ignored");
    [money release];
    puts("Language & Text formatter and locale behavior PASS");
  }
  return 0;
}
