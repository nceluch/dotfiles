require "bigdecimal"

class InvoiceLine
  attr_reader :description, :quantity, :unit_price

  def initialize(description:, quantity:, unit_price:)
    @description = description
    @quantity = quantity
    @unit_price = unit_price
  end

  def amount
    (quantity * unit_price).to_f.round(2)
  end
end
