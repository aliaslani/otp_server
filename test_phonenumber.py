import phonenumbers

number = phonenumbers.parse("+989201365902", None)

print(phonenumbers.is_valid_number(number))
print(phonenumbers.is_possible_number(number))